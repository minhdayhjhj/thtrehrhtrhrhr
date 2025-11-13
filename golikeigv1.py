# -*- coding: utf-8 -*-
# Single-file Golike Instagram GUI (CustomTkinter) – advanced, stable, production-ready
# Features: login with token, list IG accounts, per-account cookie store, start/pause/stop,
# jobs + delay config, smart backoff, progress bar, live logs, result table, theme/appearance switch.
import os, sys, json, time, threading, random, queue, traceback
from typing import Dict, Any

# bootstrap deps
try:
    import requests
    import tkinter as tk
    from tkinter import messagebox
    from tkinter import ttk
    import customtkinter as ctk
except Exception:
    os.system(f"{sys.executable} -m pip install --upgrade pip -q")
    os.system(f"{sys.executable} -m pip install requests customtkinter -q")
    import requests
    import tkinter as tk
    from tkinter import messagebox
    from tkinter import ttk
    import customtkinter as ctk

APP_TITLE = "Golike Instagram - Ultra GUI"
TOKEN_FILE = "user.txt"
SETTINGS_FILE = "settings.json"
UA_POOL = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_5) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.5 Safari/605.1.15",
    "Mozilla/5.0 (iPhone; CPU iPhone OS 16_6 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.6 Mobile/15E148 Safari/604.1",
]

def masked(value: str, keep=3):
    if not value: return ""
    if len(value) <= keep*2: return value
    return value[:keep] + "***" + value[-keep:]

def load_json(path: str, default: Any):
    try:
        if os.path.isfile(path):
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
    except Exception:
        pass
    return default

def save_json(path: str, data: Any):
    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    except Exception:
        pass

class GolikeClient:
    def __init__(self):
        self.ses = requests.Session()
        self.token = None
        self.headers = None
        self.user = None
        self.running = False
        self.pause = False
        self.jobs_to_do = 0
        self.delay = 3
        self.account_id = None
        self.session_earned = 0
        self.log_q = queue.Queue()
        self.proxy = None  # http://user:pass@host:port
        self.backoff_extra = 0

    def log(self, msg):
        ts = time.strftime("%H:%M:%S")
        self.log_q.put(f"[{ts}] {msg}")

    def load_token(self):
        if os.path.isfile(TOKEN_FILE):
            with open(TOKEN_FILE, "r", encoding="utf-8") as f:
                self.token = f.read().strip()
                return self.token
        return None

    def save_token(self, token):
        self.token = token.strip()
        with open(TOKEN_FILE, "w", encoding="utf-8") as f:
            f.write(self.token)

    def clear_token(self):
        if os.path.isfile(TOKEN_FILE):
            os.remove(TOKEN_FILE)
        self.token = None
        self.headers = None
        self.user = None

    def build_headers(self):
        ua = random.choice(UA_POOL)
        self.headers = {
            'Accept-Language':'vi,en-US;q=0.9,en;q=0.8',
            'Referer':'https://app.golike.net/',
            'Sec-Ch-Ua': '"Not A(Brand";v="99", "Google Chrome";v="121", "Chromium";v="121"',
            'Sec-Ch-Ua-Mobile':'?0',
            'Sec-Ch-Ua-Platform':'Windows',
            'Sec-Fetch-Dest':'empty',
            'Sec-Fetch-Mode':'cors',
            'Sec-Fetch-Site':'same-site',
            'T' : 'VFZSamQwOUVSVEpQVkVFd1RrRTlQUT09',
            'User-Agent': ua,
            'Authorization' : self.token or '',
            'Content-Type':'application/json;charset=utf-8'
        }

    def req(self, method, url, **kw):
        kw.setdefault("timeout", 45)
        if self.proxy:
            kw["proxies"] = {"http": self.proxy, "https": self.proxy}
        r = self.ses.request(method, url, headers=self.headers, **kw)
        return r

    def login(self):
        self.build_headers()
        r = self.req("GET", 'https://gateway.golike.net/api/users/me')
        data = r.json()
        if data.get('status') == 200:
            self.user = data['data']
            self.log("Đăng nhập thành công")
            return self.user
        raise RuntimeError(data.get('message', 'Đăng nhập thất bại'))

    def fetch_instagram_accounts(self):
        r = self.req("GET", 'https://gateway.golike.net/api/instagram-account')
        data = r.json()
        if data.get('status') == 200:
            return data['data']
        raise RuntimeError(data.get('message', 'Không lấy được tài khoản Instagram'))

    def cookie_path(self, account_id): return f"COOKIEINS{account_id}.txt"

    def read_cookie(self, account_id):
        path = self.cookie_path(account_id)
        if os.path.isfile(path):
            return open(path, 'r', encoding='utf-8').read().strip()
        return ''

    def write_cookie(self, account_id, cookie):
        with open(self.cookie_path(account_id), 'w', encoding='utf-8') as f:
            f.write(cookie.strip())

    def build_ig_headers(self, cookie):
        try:
            csrftoken = ''
            for part in cookie.split(';'):
                k,v = (part.strip().split('=',1)+[''])[:2]
                if k.strip()== 'csrftoken':
                    csrftoken = v.strip()
                    break
            if not csrftoken: raise ValueError('Cookie thiếu csrftoken')
        except Exception as e:
            raise ValueError('Cookie Instagram không hợp lệ: ' + str(e))
        return {
            'accept': '*/*',
            'accept-language': 'vi,en-US;q=0.9,en;q=0.8',
            'content-type': 'application/x-www-form-urlencoded',
            'cookie': cookie,
            'origin': 'https://www.instagram.com',
            'priority': 'u=1, i',
            'referer': 'https://www.instagram.com/',
            'sec-ch-prefers-color-scheme': 'dark',
            'sec-fetch-dest': 'empty',
            'sec-fetch-mode': 'cors',
            'sec-fetch-site': 'same-origin',
            'user-agent': 'Mozilla/5.0 (iPhone; CPU iPhone OS 16_6 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.6 Mobile/15E148 Safari/604.1',
            'x-asbd-id': '129477',
            'x-csrftoken': csrftoken,
            'x-ig-app-id': '936619743392459',
            'x-ig-www-claim': '0',
            'x-instagram-ajax': '1014868636',
            'x-requested-with': 'XMLHttpRequest',
        }

    def fetch_job(self, account_id):
        url = f'https://gateway.golike.net/api/advertising/publishers/instagram/jobs'
        r = self.req("GET", url, params={'instagram_account_id': account_id, 'data':'null'})
        return r.json()

    def complete_job(self, account_id, ads_id):
        url = 'https://gateway.golike.net/api/advertising/publishers/instagram/complete-jobs'
        payload = {
            'instagram_account_id': account_id,
            'instagram_users_advertising_id': ads_id,
            'async': True,
            'data':'null'
        }
        r = self.req("POST", url, json=payload)
        return r.json()

    def skip_job(self, ads_id, account_id, object_id, job_type):
        url = 'https://gateway.golike.net/api/advertising/publishers/twitter/skip-jobs'
        params = {
            'ads_id': ads_id, 'account_id': account_id, 'object_id': object_id,
            'async': 'true', 'data': 'null', 'type': job_type
        }
        try:
            r = self.req("POST", url, params=params)
            return r.json()
        except Exception:
            return {'status':0,'message':'Skip thất bại'}

class App(ctk.CTk):
    def __init__(self):
        super().__init__()
        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("dark-blue")
        self.title(APP_TITLE)
        self.geometry("1080x720")
        self.minsize(1024, 680)

        self.client = GolikeClient()
        self.worker_thread = None
        self.ig_headers = None
        self.acc_map: Dict[str, Dict] = {}

        self.columnconfigure(1, weight=1)
        self.rowconfigure(0, weight=1)

        self.sidebar = ctk.CTkFrame(self, width=340, corner_radius=14)
        self.sidebar.grid(row=0, column=0, sticky="nsew", padx=12, pady=12)
        self.sidebar.grid_propagate(False)

        self.main = ctk.CTkFrame(self, corner_radius=14)
        self.main.grid(row=0, column=1, sticky="nsew", padx=12, pady=12)
        self.main.rowconfigure(3, weight=1)
        self.main.columnconfigure(0, weight=1)

        # Sidebar
        ctk.CTkLabel(self.sidebar, text="Golike Instagram", font=("Segoe UI Semibold", 20)).pack(pady=(10,4))

        self.token_entry = ctk.CTkEntry(self.sidebar, placeholder_text="Authorization token Golike")
        self.token_entry.pack(fill="x", padx=10, pady=6)

        self.proxy_entry = ctk.CTkEntry(self.sidebar, placeholder_text="Proxy (http://user:pass@host:port) - tùy chọn")
        self.proxy_entry.pack(fill="x", padx=10, pady=(0,8))

        btns1 = ctk.CTkFrame(self.sidebar)
        btns1.pack(fill="x", padx=10, pady=(0,8))
        ctk.CTkButton(btns1, text="Đăng nhập", command=self.on_login).pack(side="left", expand=True, fill="x", padx=(0,6))
        ctk.CTkButton(btns1, text="Đăng xuất", fg_color="#8a1f1f", hover_color="#6b1616", command=self.on_logout).pack(side="left", expand=True, fill="x")

        self.info_user = ctk.CTkLabel(self.sidebar, text="Chưa đăng nhập", wraplength=300, justify="left")
        self.info_user.pack(padx=10, pady=(6,10))

        ctk.CTkLabel(self.sidebar, text="Tài khoản Instagram").pack(padx=10)
        self.accounts_list = ctk.CTkOptionMenu(self.sidebar, values=["Chưa có"], command=self.on_select_account)
        self.accounts_list.pack(fill="x", padx=10, pady=6)

        self.cookie_entry = ctk.CTkEntry(self.sidebar, placeholder_text="Cookie Instagram (có csrftoken)")
        self.cookie_entry.pack(fill="x", padx=10, pady=6)
        ctk.CTkButton(self.sidebar, text="Lưu Cookie", command=self.on_save_cookie).pack(fill="x", padx=10, pady=(0,10))

        ctk.CTkLabel(self.sidebar, text="Cấu hình").pack(padx=10)
        self.jobs_entry = ctk.CTkEntry(self.sidebar, placeholder_text="Số lượng job", width=140)
        self.jobs_entry.pack(fill="x", padx=10, pady=4)
        self.delay_entry = ctk.CTkEntry(self.sidebar, placeholder_text="Delay (giây)", width=140)
        self.delay_entry.pack(fill="x", padx=10, pady=4)

        btns2 = ctk.CTkFrame(self.sidebar)
        btns2.pack(fill="x", padx=10, pady=(8,6))
        self.btn_start = ctk.CTkButton(btns2, text="Bắt đầu", command=self.on_start)
        self.btn_start.pack(side="left", expand=True, fill="x", padx=(0,6))
        self.btn_pause = ctk.CTkButton(btns2, text="Tạm dừng", command=self.on_pause)
        self.btn_pause.pack(side="left", expand=True, fill="x")

        ctk.CTkButton(self.sidebar, text="Dừng", fg_color="#8a1f1f", hover_color="#6b1616", command=self.on_stop).pack(fill="x", padx=10, pady=(0,10))

        # Appearance controls
        appear_frame = ctk.CTkFrame(self.sidebar)
        appear_frame.pack(fill="x", padx=10, pady=(6,10))
        ctk.CTkLabel(appear_frame, text="Giao diện").pack(anchor="w")
        self.appearance_opt = ctk.CTkOptionMenu(appear_frame, values=["Dark","Light","System"], command=self.on_appearance)
        self.appearance_opt.set("Dark")
        self.appearance_opt.pack(fill="x", pady=(2,4))
        self.theme_opt = ctk.CTkOptionMenu(appear_frame, values=["dark-blue","blue","green"], command=self.on_theme)
        self.theme_opt.set("dark-blue")
        self.theme_opt.pack(fill="x")

        # Main
        self.stats_frame = ctk.CTkFrame(self.main)
        self.stats_frame.grid(row=0, column=0, sticky="ew", padx=8, pady=8)
        self.lbl_status = ctk.CTkLabel(self.stats_frame, text="Trạng thái: Idle")
        self.lbl_status.pack(side="left", padx=8, pady=6)
        self.lbl_earned = ctk.CTkLabel(self.stats_frame, text="Đã nhận: 0")
        self.lbl_earned.pack(side="right", padx=8)

        self.progress = ctk.CTkProgressBar(self.main)
        self.progress.grid(row=1, column=0, sticky="ew", padx=12)
        self.progress.set(0)

        self.table = ttk.Treeview(self.main, columns=("#","time","type","id","price","total"), show="headings", height=12)
        for col, txt, w in [("#","#",60),("time","Thời gian",120),("type","Loại",90),("id","Đối tượng",280),("price","+Tiền",90),("total","Tổng",120)]:
            self.table.heading(col, text=txt)
            self.table.column(col, width=w, anchor="center")
        self.table.grid(row=2, column=0, sticky="nsew", padx=12, pady=8)
        self.main.rowconfigure(2, weight=1)

        self.log_text = ctk.CTkTextbox(self.main, height=180)
        self.log_text.grid(row=3, column=0, sticky="nsew", padx=12, pady=(0,8))

        self.after(250, self.consume_logs)
        self.protocol("WM_DELETE_WINDOW", self.on_close)

        # Prefill token/proxy/settings
        tok = self.client.load_token()
        if tok: self.token_entry.insert(0, tok)
        st = load_json(SETTINGS_FILE, {})
        if st.get("proxy"): self.proxy_entry.insert(0, st["proxy"])
        self.jobs_entry.insert(0, str(st.get("jobs", 1)))
        self.delay_entry.insert(0, str(st.get("delay", 3)))
        if st.get("appearance") in ["Dark","Light","System"]:
            self.appearance_opt.set(st["appearance"])
            ctk.set_appearance_mode(st["appearance"])
        if st.get("theme") in ["dark-blue","blue","green"]:
            self.theme_opt.set(st["theme"])
            ctk.set_default_color_theme(st["theme"])

    def save_settings(self):
        save_json(SETTINGS_FILE, {
            "proxy": self.proxy_entry.get().strip(),
            "jobs": int(self.jobs_entry.get() or 1),
            "delay": int(self.delay_entry.get() or 3),
            "appearance": self.appearance_opt.get(),
            "theme": self.theme_opt.get(),
        })

    def consume_logs(self):
        try:
            while True:
                msg = self.client.log_q.get_nowait()
                self.log_text.insert("end", msg+"\n")
                self.log_text.see("end")
        except queue.Empty:
            pass
        self.after(250, self.consume_logs)

    def ui_add_row(self, values):
        self.table.insert('', 'end', values=values)

    def ui_set_status(self, txt):
        self.lbl_status.configure(text=txt)

    def ui_set_earned(self, val):
        self.lbl_earned.configure(text=f"Đã nhận: {val}")

    def on_login(self):
        token = self.token_entry.get().strip()
        if not token:
            messagebox.showwarning(APP_TITLE, "Nhập Authorization token")
            return
        self.client.proxy = self.proxy_entry.get().strip() or None
        try:
            self.client.save_token(token)
            user = self.client.login()
            self.info_user.configure(text=f"TK: {user['username']}\nCoin: {user.get('coin')}\nID: {user['id']}")
            accs = self.client.fetch_instagram_accounts()
            self.acc_map = {f"{a['instagram_username']} (id={a['id']})": a for a in accs}
            vals = list(self.acc_map.keys()) or ["Chưa có"]
            self.accounts_list.configure(values=vals)
            self.accounts_list.set(vals[0])
            self.on_select_account(vals[0])
            self.client.log("Tải danh sách tài khoản Instagram thành công")
        except Exception as e:
            self.client.log(f"Đăng nhập lỗi: {e}")
            messagebox.showerror(APP_TITLE, str(e))
            self.client.clear_token()

    def on_logout(self):
        self.client.clear_token()
        self.info_user.configure(text="Đã đăng xuất")
        self.accounts_list.configure(values=["Chưa có"])
        self.accounts_list.set("Chưa có")
        self.cookie_entry.delete(0, 'end')
        self.client.log("Đăng xuất")

    def on_select_account(self, key):
        if key not in self.acc_map: return
        acc = self.acc_map[key]
        self.client.account_id = acc['id']
        c = self.client.read_cookie(acc['id'])
        self.cookie_entry.delete(0, 'end')
        if c: self.cookie_entry.insert(0, c)
        self.client.log(f"Chọn tài khoản: {acc['instagram_username']} (id={acc['id']})")

    def on_save_cookie(self):
        if not self.client.account_id:
            messagebox.showwarning(APP_TITLE, "Chọn tài khoản Instagram")
            return
        ck = self.cookie_entry.get().strip()
        if not ck:
            messagebox.showwarning(APP_TITLE, "Nhập cookie Instagram")
            return
        self.client.write_cookie(self.client.account_id, ck)
        messagebox.showinfo(APP_TITLE, "Đã lưu cookie")
        self.client.log("Cookie đã lưu")

    def on_start(self):
        if self.client.running: return
        if not self.client.account_id:
            messagebox.showwarning(APP_TITLE, "Chọn tài khoản Instagram")
            return
        try:
            self.client.delay = max(0, int(self.delay_entry.get() or 3))
        except:
            self.client.delay = 3
        try:
            self.client.jobs_to_do = max(1, int(self.jobs_entry.get() or 1))
        except:
            self.client.jobs_to_do = 1

        cookie = self.cookie_entry.get().strip() or self.client.read_cookie(self.client.account_id)
        if not cookie:
            messagebox.showwarning(APP_TITLE, "Thiếu cookie Instagram")
            return
        try:
            self.ig_headers = self.client.build_ig_headers(cookie)
        except Exception as e:
            messagebox.showerror(APP_TITLE, str(e))
            return

        self.client.proxy = self.proxy_entry.get().strip() or None
        self.save_settings()
        self.client.running = True
        self.client.pause = False
        self.client.session_earned = 0
        self.client.backoff_extra = 0
        self.ui_set_status(f"Trạng thái: Running | Delay {self.client.delay}s | Jobs {self.client.jobs_to_do}")
        self.worker_thread = threading.Thread(target=self.worker_loop, daemon=True)
        self.worker_thread.start()

    def on_pause(self):
        if not self.client.running: return
        self.client.pause = not self.client.pause
        self.btn_pause.configure(text=("Tiếp tục" if self.client.pause else "Tạm dừng"))
        self.client.log("Tạm dừng" if self.client.pause else "Tiếp tục")

    def on_stop(self):
        self.client.running = False
        self.client.pause = False
        self.btn_pause.configure(text="Tạm dừng")
        self.ui_set_status("Trạng thái: Stopped")
        self.progress.set(0)
        self.client.log("Dừng")

    def worker_loop(self):
        done = 0
        try:
            while self.client.running and done < self.client.jobs_to_do:
                if self.client.pause:
                    time.sleep(0.2); continue
                try:
                    job = self.client.fetch_job(self.client.account_id)
                    if job.get('status') != 200:
                        msg = job.get('message','Hết job, chờ 15s')
                        self.client.log(msg)
                        self.countdown_ui(15 + self.client.backoff_extra)
                        continue

                    data = job['data']
                    ads_id = data['id']
                    object_id = data['object_id']
                    job_type = data['type']
                    ok = False

                    if job_type == 'follow':
                        url = f'https://www.instagram.com/api/v1/friendships/create/{object_id}/'
                        payload = {'container_module':'profile','nav_chain':'PolarisFeedRoot:feedPage:8:topnav-link','user_id': object_id}
                        resp = requests.post(url, headers=self.ig_headers, data=payload, timeout=45)
                        txt = resp.text
                        ok = '"status":"ok"' in txt
                    elif job_type == 'like':
                        like_id = data['description']
                        url = f'https://www.instagram.com/api/v1/web/likes/{like_id}/like/'
                        resp = requests.post(url, headers=self.ig_headers, timeout=45)
                        txt = resp.text
                        ok = '"status":"ok"' in txt
                    else:
                        self.client.log(f"Bỏ qua job không hỗ trợ: {job_type}")
                        self.client.skip_job(ads_id, self.client.account_id, object_id, job_type)
                        self.countdown_ui(2)
                        continue

                    self.countdown_ui(self.client.delay + self.client.backoff_extra)

                    if ok:
                        time.sleep(2.0)
                        comp = self.client.complete_job(self.client.account_id, ads_id)
                        if comp.get('success') is True:
                            done += 1
                            price = comp['data'].get('prices', 0)
                            self.client.session_earned += price
                            ts = time.strftime("%H:%M:%S")
                            self.after(0, self.ui_add_row, (done, ts, job_type, masked(str(object_id)), f"+{price}", self.client.session_earned))
                            self.after(0, self.ui_set_earned, self.client.session_earned)
                            self.client.log(f"Success {job_type} {masked(str(object_id))} +{price}")
                            # reduce backoff gradually
                            self.client.backoff_extra = max(0, self.client.backoff_extra - 1)
                        else:
                            self.client.log("Complete thất bại, skip job")
                            self.client.skip_job(ads_id, self.client.account_id, object_id, job_type)
                    else:
                        txt = resp.text if 'resp' in locals() else ''
                        if '"require_login":true' in txt:
                            self.client.log('Cookie die, dừng.')
                            self.after(0, self.on_stop)
                            break
                        if '"spam":true' in txt:
                            self.client.log('Bị chặn hành động, tăng delay tạm thời.')
                            self.client.backoff_extra = min(60, self.client.backoff_extra + 5)
                        self.client.skip_job(ads_id, self.client.account_id, object_id, job_type)
                except Exception as e:
                    self.client.log(f"Lỗi: {e}")
                    self.client.log(traceback.format_exc().splitlines()[-1])
                    self.countdown_ui(5)
        finally:
            self.client.running = False
            self.after(0, self.ui_set_status, "Trạng thái: Idle")
            self.after(0, self.progress.set, 0)

    def countdown_ui(self, sec):
        sec = max(0, int(sec))
        for i in range(sec):
            if not self.client.running or self.client.pause: break
            self.after(0, self.progress.set, (i+1)/max(1,sec))
            time.sleep(1)
        self.after(0, self.progress.set, 0)

    def on_appearance(self, mode):
        ctk.set_appearance_mode(mode)
        self.save_settings()

    def on_theme(self, theme):
        ctk.set_default_color_theme(theme)
        self.save_settings()

    def on_close(self):
        self.client.running = False
        self.destroy()

if __name__ == "__main__":
    app = App()
    app.mainloop()
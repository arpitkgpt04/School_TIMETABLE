import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import sqlite3
import datetime
import webbrowser
import os
import random
import csv
import shutil

DB_FILE = "school_timetable.db"
DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"]


class TimetableApp:
    def __init__(self, root):
        self.root = root
        self.root.title("School Timetable, Optional Subjects, Round/Break Duty & Arrangement Manager")
        self.root.geometry("1300x820")
        self.root.configure(bg="#f4f6f9")

        self.init_db()
        self.setup_styles()
        self.build_ui()
        self.refresh_all_data()

    # -------------------- DATABASE SETUP --------------------
    def init_db(self):
        self.conn = sqlite3.connect(DB_FILE)
        self.cur = self.conn.cursor()

        # App Metadata / Session Settings
        self.cur.execute("""
            CREATE TABLE IF NOT EXISTS app_settings (
                key TEXT PRIMARY KEY,
                value TEXT
            )
        """)
        self.cur.execute("INSERT OR IGNORE INTO app_settings VALUES ('session_name', '2026-27')")
        self.cur.execute("INSERT OR IGNORE INTO app_settings VALUES ('is_locked', '0')")
        self.cur.execute("INSERT OR IGNORE INTO app_settings VALUES ('last_updated', 'Not generated yet')")

        # Master Lists
        self.cur.execute("CREATE TABLE IF NOT EXISTS teachers (id INTEGER PRIMARY KEY, name TEXT UNIQUE)")
        self.cur.execute("CREATE TABLE IF NOT EXISTS classes (id INTEGER PRIMARY KEY, name TEXT UNIQUE)")
        self.cur.execute("CREATE TABLE IF NOT EXISTS subjects (id INTEGER PRIMARY KEY, name TEXT UNIQUE)")

        # Time & Break Settings
        self.cur.execute("""
            CREATE TABLE IF NOT EXISTS periods (
                period_num INTEGER PRIMARY KEY,
                label TEXT,
                start_time TEXT,
                end_time TEXT,
                is_break INTEGER DEFAULT 0
            )
        """)

        # Teacher Workload Allocation
        self.cur.execute("""
            CREATE TABLE IF NOT EXISTS teacher_allocations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                teacher_name TEXT,
                class_name TEXT,
                subject_name TEXT,
                periods_per_week INTEGER,
                double_periods INTEGER DEFAULT 0,
                optional_group TEXT DEFAULT '',
                UNIQUE(teacher_name, class_name, subject_name)
            )
        """)

        # Safe migration for existing databases
        self.cur.execute("PRAGMA table_info(teacher_allocations)")
        cols = [row[1] for row in self.cur.fetchall()]
        if "double_periods" not in cols:
            self.cur.execute("ALTER TABLE teacher_allocations ADD COLUMN double_periods INTEGER DEFAULT 0")
        if "optional_group" not in cols:
            self.cur.execute("ALTER TABLE teacher_allocations ADD COLUMN optional_group TEXT DEFAULT ''")

        # Permanent Session Base Timetable
        self.cur.execute("""
            CREATE TABLE IF NOT EXISTS base_timetable (
                day TEXT,
                class_name TEXT,
                period_num INTEGER,
                teacher_name TEXT,
                subject_name TEXT,
                optional_group TEXT DEFAULT '',
                PRIMARY KEY (day, class_name, period_num)
            )
        """)

        self.cur.execute("PRAGMA table_info(base_timetable)")
        bt_cols = [row[1] for row in self.cur.fetchall()]
        if "optional_group" not in bt_cols:
            self.cur.execute("ALTER TABLE base_timetable ADD COLUMN optional_group TEXT DEFAULT ''")

        # Permanent Session Round & Break Duties
        self.cur.execute("""
            CREATE TABLE IF NOT EXISTS base_duties (
                day TEXT,
                period_num INTEGER,
                duty_type TEXT,
                teacher_name TEXT,
                PRIMARY KEY (day, period_num)
            )
        """)

        # Daily Arrangements Log
        self.cur.execute("""
            CREATE TABLE IF NOT EXISTS arrangements (
                date_str TEXT,
                period_num INTEGER,
                class_name TEXT,
                subject_name TEXT,
                absent_teacher TEXT,
                assigned_teacher TEXT,
                is_manual INTEGER DEFAULT 0,
                PRIMARY KEY (date_str, period_num, class_name, absent_teacher)
            )
        """)

        # Daily Active Duties Log
        self.cur.execute("""
            CREATE TABLE IF NOT EXISTS daily_duties (
                date_str TEXT,
                period_num INTEGER,
                duty_type TEXT,
                teacher_name TEXT,
                note TEXT,
                PRIMARY KEY (date_str, period_num)
            )
        """)

        # Seed default periods if empty
        self.cur.execute("SELECT COUNT(*) FROM periods")
        if self.cur.fetchone()[0] == 0:
            default_periods = [
                (1, "Period 1", "08:00", "08:40", 0),
                (2, "Period 2", "08:40", "09:20", 0),
                (3, "Period 3", "09:20", "10:00", 0),
                (4, "Short Break", "10:00", "10:20", 1),
                (5, "Period 4", "10:20", "11:00", 0),
                (6, "Period 5", "11:00", "11:40", 0),
                (7, "Lunch Break", "11:40", "12:10", 1),
                (8, "Period 6", "12:10", "12:50", 0),
                (9, "Period 7", "12:50", "01:30", 0),
            ]
            self.cur.executemany("INSERT INTO periods VALUES (?, ?, ?, ?, ?)", default_periods)

        # Seed sample master data if fresh
        self.cur.execute("SELECT COUNT(*) FROM teachers")
        if self.cur.fetchone()[0] == 0:
            for t in ["Mr. Sharma", "Ms. Verma", "Mrs. Gupta", "Mr. Singh", "Ms. Nair", "Mr. Das", "Mrs. Roy", "Mr. Mehta"]:
                self.cur.execute("INSERT OR IGNORE INTO teachers (name) VALUES (?)", (t,))
            for c in ["IX-A", "IX-B", "X-A", "X-B"]:
                self.cur.execute("INSERT OR IGNORE INTO classes (name) VALUES (?)", (c,))
            for s in ["English", "Mathematics", "Science", "Social Science", "AI / Computer", "Hindi", "Sanskrit", "French"]:
                self.cur.execute("INSERT OR IGNORE INTO subjects (name) VALUES (?)", (s,))

        self.conn.commit()

    def get_setting(self, key, default=""):
        self.cur.execute("SELECT value FROM app_settings WHERE key = ?", (key,))
        row = self.cur.fetchone()
        return row[0] if row else default

    def set_setting(self, key, value):
        self.cur.execute("INSERT OR REPLACE INTO app_settings (key, value) VALUES (?, ?)", (key, str(value)))
        self.conn.commit()

    # -------------------- UI STYLING --------------------
    def setup_styles(self):
        style = ttk.Style()
        style.theme_use("clam")
        style.configure("TNotebook", background="#f4f6f9", borderwidth=0)
        style.configure("TNotebook.Tab", font=("Segoe UI", 9, "bold"), padding=[10, 8])
        style.configure("Treeview", font=("Segoe UI", 9), rowheight=26)
        style.configure("Treeview.Heading", font=("Segoe UI", 9, "bold"), background="#1e3a5f", foreground="white")
        style.configure("Action.TButton", font=("Segoe UI", 9, "bold"), padding=6)

    # -------------------- MAIN UI LAYOUT --------------------
    def build_ui(self):
        header = tk.Frame(self.root, bg="#1e3a5f", height=52)
        header.pack(fill="x")
        tk.Label(
            header,
            text="SCHOOL TIMETABLE, OPTIONAL SUBJECTS, ROUND/BREAK DUTY & SUBSTITUTION SYSTEM",
            bg="#1e3a5f",
            fg="white",
            font=("Segoe UI", 12, "bold")
        ).pack(side="left", padx=20, pady=12)

        self.header_session_var = tk.StringVar()
        tk.Label(
            header,
            textvariable=self.header_session_var,
            bg="#1e3a5f",
            fg="#ffd166",
            font=("Segoe UI", 10, "bold")
        ).pack(side="right", padx=20)

        self.notebook = ttk.Notebook(self.root)
        self.notebook.pack(fill="both", expand=True, padx=10, pady=8)

        self.tab_arrangements = tk.Frame(self.notebook, bg="#f4f6f9")
        self.tab_timetable = tk.Frame(self.notebook, bg="#f4f6f9")
        self.tab_teacher_view = tk.Frame(self.notebook, bg="#f4f6f9")
        self.tab_allocations = tk.Frame(self.notebook, bg="#f4f6f9")
        self.tab_timings = tk.Frame(self.notebook, bg="#f4f6f9")
        self.tab_masters = tk.Frame(self.notebook, bg="#f4f6f9")

        self.notebook.add(self.tab_arrangements, text=" 1. Daily Arrangements & Duties ")
        self.notebook.add(self.tab_timetable, text=" 2. Session Master Timetable ")
        self.notebook.add(self.tab_teacher_view, text=" 3. Teacher-Wise Timetable ")
        self.notebook.add(self.tab_allocations, text=" 4. Class Allocation & Optional Groups ")
        self.notebook.add(self.tab_timings, text=" 5. Time & Breaks ")
        self.notebook.add(self.tab_masters, text=" 6. Masters ")

        self.build_arrangements_tab()
        self.build_timetable_tab()
        self.build_teacher_view_tab()
        self.build_allocations_tab()
        self.build_timings_tab()
        self.build_masters_tab()

    # ==================== HELPER PARSERS ====================
    @staticmethod
    def split_parallel(val):
        if not val:
            return []
        return [x.strip() for x in str(val).split("|") if x.strip()]

    # ==================== TAB 1: DAILY ARRANGEMENTS & DUTIES ====================
    def build_arrangements_tab(self):
        top_bar = tk.Frame(self.tab_arrangements, bg="#ffffff", bd=1, relief="solid")
        top_bar.pack(fill="x", padx=10, pady=6)

        tk.Label(top_bar, text="Date (YYYY-MM-DD):", bg="white", font=("Segoe UI", 9, "bold")).pack(side="left", padx=(10, 5), pady=8)
        self.arr_date_var = tk.StringVar(value=datetime.date.today().strftime("%Y-%m-%d"))
        date_entry = tk.Entry(top_bar, textvariable=self.arr_date_var, width=12, font=("Segoe UI", 10))
        date_entry.pack(side="left", padx=4)
        date_entry.bind("<FocusOut>", lambda e: self.sync_day_from_date())

        tk.Label(top_bar, text="Day:", bg="white", font=("Segoe UI", 9, "bold")).pack(side="left", padx=(10, 5))
        self.arr_day_var = tk.StringVar(value=datetime.date.today().strftime("%A"))
        if self.arr_day_var.get() not in DAYS:
            self.arr_day_var.set("Monday")
        ttk.Combobox(top_bar, textvariable=self.arr_day_var, values=DAYS, width=11, state="readonly").pack(side="left", padx=4)

        ttk.Button(top_bar, text="Auto-Generate Arrangements & Duties", style="Action.TButton", command=self.generate_arrangements).pack(side="left", padx=10)
        ttk.Button(top_bar, text="Print Daily Sheet", style="Action.TButton", command=self.print_arrangements).pack(side="right", padx=8)
        ttk.Button(top_bar, text="Export Daily CSV", style="Action.TButton", command=self.export_arrangements_csv).pack(side="right", padx=4)
        ttk.Button(top_bar, text="Load Saved Date", command=self.load_saved_arrangements).pack(side="right", padx=4)

        main_pane = tk.Frame(self.tab_arrangements, bg="#f4f6f9")
        main_pane.pack(fill="both", expand=True, padx=10, pady=4)

        left_panel = tk.Frame(main_pane, bg="#f4f6f9", width=290)
        left_panel.pack(side="left", fill="y", padx=(0, 8))
        left_panel.pack_propagate(False)

        tk.Label(left_panel, text="Step A: Select Absent Teachers", bg="#d9534f", fg="white", font=("Segoe UI", 9, "bold"), pady=5).pack(fill="x")
        self.absent_listbox = tk.Listbox(left_panel, selectmode="multiple", exportselection=False, font=("Segoe UI", 9), height=11)
        self.absent_listbox.pack(fill="x", pady=(0, 8))

        tk.Label(left_panel, text="Step B: 'No-Arrangement' Staff Today", bg="#f0ad4e", fg="black", font=("Segoe UI", 9, "bold"), pady=5).pack(fill="x")
        tk.Label(left_panel, text="(Exempt from substitutions, round & break duty)", bg="#f4f6f9", font=("Segoe UI", 8, "italic")).pack(fill="x")
        self.no_arr_listbox = tk.Listbox(left_panel, selectmode="multiple", exportselection=False, font=("Segoe UI", 9), height=11)
        self.no_arr_listbox.pack(fill="both", expand=True)

        right_panel = tk.Frame(main_pane, bg="#f4f6f9")
        right_panel.pack(side="right", fill="both", expand=True)

        arr_box = tk.LabelFrame(right_panel, text="Class Substitution Arrangements (Uses Fixed Session Master Timetable)", bg="white", font=("Segoe UI", 10, "bold"))
        arr_box.pack(fill="both", expand=True, pady=(0, 6))

        manual_bar = tk.Frame(arr_box, bg="white", pady=4)
        manual_bar.pack(fill="x", padx=6)

        tk.Label(manual_bar, text="Period:", bg="white").grid(row=0, column=0, padx=2)
        self.man_period_cb = ttk.Combobox(manual_bar, width=13, state="readonly")
        self.man_period_cb.grid(row=0, column=1, padx=2)

        tk.Label(manual_bar, text="Class:", bg="white").grid(row=0, column=2, padx=2)
        self.man_class_cb = ttk.Combobox(manual_bar, width=9, state="readonly")
        self.man_class_cb.grid(row=0, column=3, padx=2)

        tk.Label(manual_bar, text="Absent:", bg="white").grid(row=0, column=4, padx=2)
        self.man_absent_cb = ttk.Combobox(manual_bar, width=14, state="readonly")
        self.man_absent_cb.grid(row=0, column=5, padx=2)

        tk.Label(manual_bar, text="Substitute:", bg="white").grid(row=1, column=0, padx=2, pady=4)
        self.man_assign_cb = ttk.Combobox(manual_bar, width=14, state="readonly")
        self.man_assign_cb.grid(row=1, column=1, padx=2, pady=4)

        tk.Label(manual_bar, text="Subject:", bg="white").grid(row=1, column=2, padx=2)
        self.man_subj_cb = ttk.Combobox(manual_bar, width=13, state="readonly")
        self.man_subj_cb.grid(row=1, column=3, padx=2)

        ttk.Button(manual_bar, text="Save Manual Entry", command=self.save_manual_arrangement).grid(row=1, column=4, padx=4, sticky="ew")
        ttk.Button(manual_bar, text="Delete Row", command=self.delete_arrangement_row).grid(row=1, column=5, padx=4, sticky="ew")

        cols = ("Period", "Time", "Class", "Subject", "Absent Teacher", "Assigned Substitute", "Mode")
        self.arr_tree = ttk.Treeview(arr_box, columns=cols, show="headings", height=8)
        for col in cols:
            self.arr_tree.heading(col, text=col)
            self.arr_tree.column(col, width=110, anchor="center")
        self.arr_tree.pack(fill="both", expand=True, padx=6, pady=4)
        self.arr_tree.bind("<<TreeviewSelect>>", self.on_arr_row_select)

        duty_box = tk.LabelFrame(right_panel, text="Daily School Round Duty (Every Period) & Break Duty Roster", bg="white", font=("Segoe UI", 10, "bold"))
        duty_box.pack(fill="x")

        duty_ctrl = tk.Frame(duty_box, bg="white", pady=4)
        duty_ctrl.pack(fill="x", padx=6)

        tk.Label(duty_ctrl, text="Slot:", bg="white").pack(side="left", padx=3)
        self.duty_slot_cb = ttk.Combobox(duty_ctrl, width=18, state="readonly")
        self.duty_slot_cb.pack(side="left", padx=3)

        tk.Label(duty_ctrl, text="Assign Duty Teacher:", bg="white").pack(side="left", padx=3)
        self.duty_teacher_cb = ttk.Combobox(duty_ctrl, width=18, state="readonly")
        self.duty_teacher_cb.pack(side="left", padx=3)

        ttk.Button(duty_ctrl, text="Update Duty Teacher", command=self.save_manual_duty).pack(side="left", padx=8)

        d_cols = ("Slot", "Time", "Duty Type", "Assigned Teacher", "Status / Rule Check")
        self.duty_tree = ttk.Treeview(duty_box, columns=d_cols, show="headings", height=6)
        for col in d_cols:
            self.duty_tree.heading(col, text=col)
            self.duty_tree.column(col, width=140, anchor="center")
        self.duty_tree.column("Status / Rule Check", width=260)
        self.duty_tree.pack(fill="x", padx=6, pady=4)
        self.duty_tree.bind("<<TreeviewSelect>>", self.on_duty_row_select)

    def sync_day_from_date(self):
        try:
            dt = datetime.datetime.strptime(self.arr_date_var.get().strip(), "%Y-%m-%d").date()
            day_name = dt.strftime("%A")
            if day_name in DAYS:
                self.arr_day_var.set(day_name)
        except ValueError:
            pass

    def export_arrangements_csv(self):
        date_str = self.arr_date_var.get().strip()
        day = self.arr_day_var.get().strip()
        s_name = self.get_setting("session_name", "2026-27")
        arr_rows = [self.arr_tree.item(i)["values"] for i in self.arr_tree.get_children()]
        duty_rows = [self.duty_tree.item(i)["values"] for i in self.duty_tree.get_children()]

        if not arr_rows and not duty_rows:
            messagebox.showinfo("Nothing to Export", "No arrangements or duties found for this date.")
            return

        file_path = filedialog.asksaveasfilename(
            title="Export Daily Arrangements & Duties to CSV",
            defaultextension=".csv",
            initialfile=f"Daily_Arrangements_{date_str}.csv",
            filetypes=[("CSV Files (Excel)", "*.csv")]
        )
        if not file_path:
            return

        try:
            with open(file_path, "w", newline="", encoding="utf-8-sig") as f:
                writer = csv.writer(f)
                writer.writerow([f"DAILY ARRANGEMENT, ROUND & BREAK DUTY SHEET (SESSION {s_name})"])
                writer.writerow(["Date:", date_str, "Day:", day])
                writer.writerow([])

                writer.writerow(["1. CLASS SUBSTITUTION ARRANGEMENTS"])
                writer.writerow(["Period", "Timing", "Class", "Subject", "Absent Teacher", "Assigned Substitute", "Mode"])
                if arr_rows:
                    for r in arr_rows:
                        writer.writerow(r)
                else:
                    writer.writerow(["No class substitutions recorded"])

                writer.writerow([])
                writer.writerow(["2. SCHOOL ROUND DUTY & BREAK SUPERVISION ROSTER"])
                writer.writerow(["Slot", "Timing", "Duty Type", "Assigned Teacher", "Status / Remarks"])
                if duty_rows:
                    for r in duty_rows:
                        writer.writerow(r)
                else:
                    writer.writerow(["No duties recorded"])

            messagebox.showinfo("Exported", f"Daily arrangements and duties saved to:\n{file_path}")
        except Exception as e:
            messagebox.showerror("Export Error", f"Failed to export CSV:\n{e}")

    # ==================== TAB 2: SESSION MASTER TIMETABLE & DUTIES GRID ====================
    def build_timetable_tab(self):
        session_bar = tk.Frame(self.tab_timetable, bg="#e8eef5", bd=1, relief="solid")
        session_bar.pack(fill="x", padx=10, pady=(6, 2))

        tk.Label(session_bar, text="Academic Session:", bg="#e8eef5", font=("Segoe UI", 9, "bold")).pack(side="left", padx=(10, 4), pady=6)
        self.session_name_var = tk.StringVar(value=self.get_setting("session_name", "2026-27"))
        tk.Entry(session_bar, textvariable=self.session_name_var, width=10, font=("Segoe UI", 9, "bold")).pack(side="left", padx=2)
        ttk.Button(session_bar, text="Save Session Name", command=self.save_session_name).pack(side="left", padx=4)

        self.lock_status_lbl = tk.Label(session_bar, text="", bg="#e8eef5", font=("Segoe UI", 9, "bold"))
        self.lock_status_lbl.pack(side="left", padx=14)

        self.lock_btn = ttk.Button(session_bar, text="Lock for Session", style="Action.TButton", command=self.toggle_session_lock)
        self.lock_btn.pack(side="right", padx=10, pady=4)

        ttk.Button(session_bar, text="Restore Backup", command=self.restore_db_backup).pack(side="right", padx=4)
        ttk.Button(session_bar, text="Save Session Backup (.db)", command=self.save_db_backup).pack(side="right", padx=4)

        ctrl_frame = tk.Frame(self.tab_timetable, bg="white", bd=1, relief="solid")
        ctrl_frame.pack(fill="x", padx=10, pady=4)

        tk.Label(ctrl_frame, text="View Day:", bg="white", font=("Segoe UI", 10, "bold")).pack(side="left", padx=(10, 5), pady=8)
        self.tt_day_var = tk.StringVar(value="Monday")
        day_cb = ttk.Combobox(ctrl_frame, textvariable=self.tt_day_var, values=DAYS, width=11, state="readonly")
        day_cb.pack(side="left", padx=4)
        day_cb.bind("<<ComboboxSelected>>", lambda e: self.load_base_timetable_grid())

        tk.Label(ctrl_frame, text="Max Consec:", bg="white", font=("Segoe UI", 9, "bold")).pack(side="left", padx=(10, 3))
        self.max_consec_var = tk.StringVar(value="3")
        ttk.Combobox(ctrl_frame, textvariable=self.max_consec_var, values=["2", "3", "4", "5"], width=3, state="readonly").pack(side="left", padx=2)

        self.autogen_btn = ttk.Button(ctrl_frame, text="Auto-Generate Full Week", style="Action.TButton", command=self.auto_generate_base_timetable)
        self.autogen_btn.pack(side="left", padx=10)

        self.save_day_btn = ttk.Button(ctrl_frame, text="Save Day Edits", style="Action.TButton", command=self.save_base_timetable_grid)
        self.save_day_btn.pack(side="left", padx=3)

        ttk.Button(ctrl_frame, text="Print Day", style="Action.TButton", command=self.print_master_timetable).pack(side="right", padx=8)
        ttk.Button(ctrl_frame, text="Export Full Week CSV", style="Action.TButton", command=self.export_master_timetable_csv).pack(side="right", padx=4)

        tk.Label(
            self.tab_timetable,
            text="Once generated, this Monday–Saturday Master Timetable stays FIXED for the entire session. Use 'Export Full Week CSV' to open the entire week's schedule in Excel.",
            bg="#f4f6f9",
            font=("Segoe UI", 9, "italic")
        ).pack(anchor="w", padx=12)

        canvas_container = tk.Frame(self.tab_timetable, bg="white", bd=1, relief="solid")
        canvas_container.pack(fill="both", expand=True, padx=10, pady=6)

        self.tt_canvas = tk.Canvas(canvas_container, bg="white")
        v_scroll = ttk.Scrollbar(canvas_container, orient="vertical", command=self.tt_canvas.yview)
        h_scroll = ttk.Scrollbar(canvas_container, orient="horizontal", command=self.tt_canvas.xview)
        self.tt_grid_frame = tk.Frame(self.tt_canvas, bg="white")

        self.tt_grid_frame.bind("<Configure>", lambda e: self.tt_canvas.configure(scrollregion=self.tt_canvas.bbox("all")))
        self.tt_canvas.create_window((0, 0), window=self.tt_grid_frame, anchor="nw")
        self.tt_canvas.configure(yscrollcommand=v_scroll.set, xscrollcommand=h_scroll.set)

        v_scroll.pack(side="right", fill="y")
        h_scroll.pack(side="bottom", fill="x")
        self.tt_canvas.pack(side="left", fill="both", expand=True)

        self.grid_widgets = {}
        self.base_duty_widgets = {}

    def export_master_timetable_csv(self):
        s_name = self.get_setting("session_name", "2026-27")
        classes = self.get_list("classes")
        periods = self.get_periods()

        self.cur.execute("SELECT day, class_name, period_num, teacher_name, subject_name, COALESCE(optional_group, '') FROM base_timetable")
        tt_map = {(r[0], r[1], r[2]): (r[3], r[4], r[5]) for r in self.cur.fetchall()}

        if not tt_map:
            messagebox.showinfo("Empty Timetable", "No session timetable found to export. Generate or save the base timetable first.")
            return

        self.cur.execute("SELECT day, period_num, duty_type, teacher_name FROM base_duties")
        duty_map = {(r[0], r[1]): (r[2], r[3]) for r in self.cur.fetchall()}

        file_path = filedialog.asksaveasfilename(
            title="Export Session Master Timetable (Monday–Saturday) to CSV",
            defaultextension=".csv",
            initialfile=f"Session_Master_Timetable_{s_name.replace('/', '-')}.csv",
            filetypes=[("CSV Files (Excel)", "*.csv")]
        )
        if not file_path:
            return

        try:
            with open(file_path, "w", newline="", encoding="utf-8-sig") as f:
                writer = csv.writer(f)
                writer.writerow([f"SESSION MASTER TIMETABLE & DUTIES — SESSION {s_name}"])
                writer.writerow([])

                header = ["Day", "Class / Duty"] + [f"{p[1]} ({p[2]}-{p[3]})" for p in periods]
                writer.writerow(header)

                for day in DAYS:
                    # Round / Break Duty row for this day
                    duty_row = [day, "ROUND / BREAK DUTY"]
                    for p in periods:
                        d_type, d_teacher = duty_map.get((day, p[0]), ("Break Duty" if p[4] == 1 else "Round Duty", "-"))
                        duty_row.append(f"{d_type}: {d_teacher or '-'}")
                    writer.writerow(duty_row)

                    # Class rows for this day
                    for cls in classes:
                        row = [day, cls]
                        for p in periods:
                            if p[4] == 1:
                                row.append("BREAK")
                            else:
                                t_str, s_str, opt_grp = tt_map.get((day, cls, p[0]), ("", "", ""))
                                if t_str or s_str:
                                    t_list = self.split_parallel(t_str)
                                    s_list = self.split_parallel(s_str)
                                    if len(t_list) > 1 or opt_grp:
                                        pairs = [
                                            f"{s_list[i] if i < len(s_list) else ''} ({t_list[i]})"
                                            for i in range(max(len(t_list), len(s_list)))
                                        ]
                                        prefix = f"[{opt_grp}] " if opt_grp else "[OPT] "
                                        row.append(prefix + " | ".join(pairs))
                                    else:
                                        row.append(f"{s_str} ({t_str})")
                                else:
                                    row.append("-")
                        writer.writerow(row)
                    writer.writerow([])

            messagebox.showinfo("Exported", f"Full Monday–Saturday Session Master Timetable exported to:\n{file_path}")
        except Exception as e:
            messagebox.showerror("Export Error", f"Failed to export CSV:\n{e}")

    def save_session_name(self):
        s_name = self.session_name_var.get().strip()
        if not s_name:
            return
        self.set_setting("session_name", s_name)
        self.update_session_lock_ui()
        messagebox.showinfo("Session Saved", f"Academic Session set to '{s_name}'.")

    def toggle_session_lock(self):
        currently_locked = self.get_setting("is_locked", "0") == "1"
        if not currently_locked:
            self.set_setting("is_locked", "1")
            messagebox.showinfo(
                "Master Timetable Locked",
                "The Session Master Timetable is now LOCKED.\n\n"
                "It will remain fixed for the entire session and cannot be overwritten until you click 'Unlock to Edit/Regenerate'."
            )
        else:
            if messagebox.askyesno(
                "Unlock Master Timetable?",
                "Unlocking allows editing or regenerating the session-wide base timetable.\n\nDo you want to unlock it?"
            ):
                self.set_setting("is_locked", "0")
        self.update_session_lock_ui()

    def update_session_lock_ui(self):
        s_name = self.get_setting("session_name", "2026-27")
        is_locked = self.get_setting("is_locked", "0") == "1"
        last_upd = self.get_setting("last_updated", "Not generated yet")

        if is_locked:
            self.lock_status_lbl.config(
                text=f"STATUS: LOCKED FOR SESSION {s_name} (Fixed since: {last_upd})",
                fg="#155724"
            )
            self.lock_btn.config(text="Unlock to Edit/Regenerate")
            self.autogen_btn.config(state="disabled")
            self.save_day_btn.config(state="disabled")
            self.header_session_var.set(f"Session: {s_name} [LOCKED]")
            for (_, t_cb, s_cb, _) in self.grid_widgets.values():
                t_cb.config(state="disabled")
                s_cb.config(state="disabled")
            for d_cb in self.base_duty_widgets.values():
                d_cb.config(state="disabled")
        else:
            self.lock_status_lbl.config(
                text=f"STATUS: UNLOCKED / EDITABLE (Last saved: {last_upd})",
                fg="#856404"
            )
            self.lock_btn.config(text="Lock for Session")
            self.autogen_btn.config(state="normal")
            self.save_day_btn.config(state="normal")
            self.header_session_var.set(f"Session: {s_name} [Editable]")
            for (_, t_cb, s_cb, _) in self.grid_widgets.values():
                t_cb.config(state="normal")
                s_cb.config(state="normal")
            for d_cb in self.base_duty_widgets.values():
                d_cb.config(state="readonly")

    def save_db_backup(self):
        s_name = self.get_setting("session_name", "2026-27").replace("/", "-")
        default_name = f"timetable_session_{s_name}_{datetime.date.today().strftime('%Y%m%d')}.db"
        dest = filedialog.asksaveasfilename(
            title="Save Session Timetable Backup",
            defaultextension=".db",
            initialfile=default_name,
            filetypes=[("SQLite Database Backup", "*.db")]
        )
        if not dest:
            return
        try:
            self.conn.commit()
            shutil.copy2(DB_FILE, dest)
            messagebox.showinfo("Backup Saved", f"Complete session timetable and records backed up to:\n{dest}")
        except Exception as e:
            messagebox.showerror("Backup Error", f"Failed to save backup:\n{e}")

    def restore_db_backup(self):
        src = filedialog.askopenfilename(
            title="Select Session Backup (.db) to Restore",
            filetypes=[("SQLite Database Backup", "*.db"), ("All Files", "*.*")]
        )
        if not src:
            return
        if not messagebox.askyesno("Confirm Restore", "This will replace your current database with the selected backup file. Continue?"):
            return
        try:
            self.conn.close()
            shutil.copy2(src, DB_FILE)
            self.init_db()
            self.refresh_all_data()
            messagebox.showinfo("Restored", "Session timetable database restored successfully!")
        except Exception as e:
            self.init_db()
            messagebox.showerror("Restore Error", f"Failed to restore backup:\n{e}")

    # ==================== TAB 3: TEACHER-WISE WEEKLY TIMETABLE ====================
    def build_teacher_view_tab(self):
        ctrl_frame = tk.Frame(self.tab_teacher_view, bg="white", bd=1, relief="solid")
        ctrl_frame.pack(fill="x", padx=10, pady=6)

        tk.Label(ctrl_frame, text="Select Teacher:", bg="white", font=("Segoe UI", 10, "bold")).pack(side="left", padx=(10, 5), pady=8)
        self.tv_teacher_var = tk.StringVar()
        self.tv_teacher_cb = ttk.Combobox(ctrl_frame, textvariable=self.tv_teacher_var, width=20, state="readonly", font=("Segoe UI", 10))
        self.tv_teacher_cb.pack(side="left", padx=5)
        self.tv_teacher_cb.bind("<<ComboboxSelected>>", lambda e: self.load_teacher_weekly_grid())

        ttk.Button(ctrl_frame, text="Refresh", command=self.load_teacher_weekly_grid).pack(side="left", padx=5)

        ttk.Button(ctrl_frame, text="Print ALL", style="Action.TButton", command=lambda: self.print_teacher_timetables(all_teachers=True)).pack(side="right", padx=8)
        ttk.Button(ctrl_frame, text="Print Teacher", style="Action.TButton", command=lambda: self.print_teacher_timetables(all_teachers=False)).pack(side="right", padx=3)
        ttk.Button(ctrl_frame, text="Export ALL Teachers CSV", style="Action.TButton", command=lambda: self.export_teacher_timetables_csv(all_teachers=True)).pack(side="right", padx=4)
        ttk.Button(ctrl_frame, text="Export Teacher CSV", style="Action.TButton", command=lambda: self.export_teacher_timetables_csv(all_teachers=False)).pack(side="right", padx=3)

        self.tv_summary_var = tk.StringVar(value="Select a teacher to view their weekly classes, optional groups, round duties, and break duties.")
        summary_bar = tk.Frame(self.tab_teacher_view, bg="#e8eef5", bd=1, relief="solid")
        summary_bar.pack(fill="x", padx=10, pady=(2, 6))
        tk.Label(summary_bar, textvariable=self.tv_summary_var, bg="#e8eef5", fg="#1e3a5f", font=("Segoe UI", 10, "bold"), pady=6).pack(side="left", padx=12)

        legend_frame = tk.Frame(summary_bar, bg="#e8eef5")
        legend_frame.pack(side="right", padx=12)
        tk.Label(legend_frame, text=" Compulsory ", bg="#d4edda", fg="#155724", font=("Segoe UI", 8, "bold"), relief="solid", bd=1).pack(side="left", padx=2)
        tk.Label(legend_frame, text=" Optional Group ", bg="#d1ecf1", fg="#0c5460", font=("Segoe UI", 8, "bold"), relief="solid", bd=1).pack(side="left", padx=2)
        tk.Label(legend_frame, text=" Round Duty ", bg="#fff3cd", fg="#856404", font=("Segoe UI", 8, "bold"), relief="solid", bd=1).pack(side="left", padx=2)
        tk.Label(legend_frame, text=" Break Duty ", bg="#f8d7da", fg="#721c24", font=("Segoe UI", 8, "bold"), relief="solid", bd=1).pack(side="left", padx=2)
        tk.Label(legend_frame, text=" Free ", bg="white", fg="#555", font=("Segoe UI", 8), relief="solid", bd=1).pack(side="left", padx=2)

        canvas_container = tk.Frame(self.tab_teacher_view, bg="white", bd=1, relief="solid")
        canvas_container.pack(fill="both", expand=True, padx=10, pady=4)

        self.tv_canvas = tk.Canvas(canvas_container, bg="white")
        v_scroll = ttk.Scrollbar(canvas_container, orient="vertical", command=self.tv_canvas.yview)
        h_scroll = ttk.Scrollbar(canvas_container, orient="horizontal", command=self.tv_canvas.xview)
        self.tv_grid_frame = tk.Frame(self.tv_canvas, bg="white")

        self.tv_grid_frame.bind("<Configure>", lambda e: self.tv_canvas.configure(scrollregion=self.tv_canvas.bbox("all")))
        self.tv_canvas.create_window((0, 0), window=self.tv_grid_frame, anchor="nw")
        self.tv_canvas.configure(yscrollcommand=v_scroll.set, xscrollcommand=h_scroll.set)

        v_scroll.pack(side="right", fill="y")
        h_scroll.pack(side="bottom", fill="x")
        self.tv_canvas.pack(side="left", fill="both", expand=True)

    def get_teacher_schedule_map(self, teacher):
        self.cur.execute("SELECT day, period_num, class_name, teacher_name, subject_name, COALESCE(optional_group, '') FROM base_timetable")
        teach_map = {}
        for day, p_num, cls, t_str, s_str, opt_grp in self.cur.fetchall():
            t_list = self.split_parallel(t_str)
            s_list = self.split_parallel(s_str)
            for idx, t_item in enumerate(t_list):
                if t_item == teacher:
                    subj_item = s_list[idx] if idx < len(s_list) else (s_list[0] if s_list else "")
                    teach_map[(day, p_num)] = (cls, subj_item, opt_grp)
        return teach_map

    def export_teacher_timetables_csv(self, all_teachers=False):
        teachers_to_export = self.get_list("teachers") if all_teachers else ([self.tv_teacher_var.get().strip()] if self.tv_teacher_var.get().strip() else [])
        if not teachers_to_export:
            messagebox.showinfo("Select Teacher", "Please select a teacher first.")
            return

        s_name = self.get_setting("session_name", "2026-27")
        periods = self.get_periods()
        default_fn = (
            f"All_Teachers_Timetables_{s_name.replace('/', '-')}.csv"
            if all_teachers
            else f"Teacher_Timetable_{teachers_to_export[0].replace(' ', '_')}_{s_name.replace('/', '-')}.csv"
        )

        file_path = filedialog.asksaveasfilename(
            title="Export Teacher Timetable(s) to CSV",
            defaultextension=".csv",
            initialfile=default_fn,
            filetypes=[("CSV Files (Excel)", "*.csv")]
        )
        if not file_path:
            return

        try:
            with open(file_path, "w", newline="", encoding="utf-8-sig") as f:
                writer = csv.writer(f)
                header = ["Day"] + [f"{p[1]} ({p[2]}-{p[3]})" for p in periods]

                for teacher in teachers_to_export:
                    teach_map = self.get_teacher_schedule_map(teacher)
                    self.cur.execute("SELECT day, period_num, duty_type FROM base_duties WHERE teacher_name = ?", (teacher,))
                    duty_map = {(r[0], r[1]): r[2] for r in self.cur.fetchall()}

                    teach_count = round_count = break_count = free_count = 0
                    day_rows = []

                    for day in DAYS:
                        row = [day]
                        for p in periods:
                            p_num, _, _, _, is_break = p
                            if (day, p_num) in teach_map:
                                cls, subj, opt_grp = teach_map[(day, p_num)]
                                teach_count += 1
                                opt_tag = f" [{opt_grp}]" if opt_grp else ""
                                row.append(f"{cls}{opt_tag} - {subj}")
                            elif (day, p_num) in duty_map:
                                d_type = duty_map[(day, p_num)]
                                if is_break:
                                    break_count += 1
                                else:
                                    round_count += 1
                                row.append(d_type.upper())
                            else:
                                if is_break:
                                    row.append("Break")
                                else:
                                    free_count += 1
                                    row.append("FREE")
                        day_rows.append(row)

                    writer.writerow([f"TEACHER TIMETABLE (SESSION {s_name}): {teacher}"])
                    writer.writerow([
                        "Teaching Periods:", teach_count,
                        "Round Duties:", round_count,
                        "Break Duties:", break_count,
                        "Free Periods:", free_count
                    ])
                    writer.writerow(header)
                    for r in day_rows:
                        writer.writerow(r)
                    writer.writerow([])

            messagebox.showinfo("Exported", f"Teacher timetable(s) exported to:\n{file_path}")
        except Exception as e:
            messagebox.showerror("Export Error", f"Failed to export CSV:\n{e}")

    def load_teacher_weekly_grid(self):
        for widget in self.tv_grid_frame.winfo_children():
            widget.destroy()

        teacher = self.tv_teacher_var.get().strip()
        periods = self.get_periods()

        tk.Label(self.tv_grid_frame, text="Day \\ Slot", bg="#1e3a5f", fg="white", font=("Segoe UI", 10, "bold"), width=14, pady=8, relief="ridge").grid(row=0, column=0, sticky="nsew")
        for col_idx, p in enumerate(periods, start=1):
            p_num, label, start, end, is_break = p
            bg_color = "#d9534f" if is_break else "#1e3a5f"
            tk.Label(self.tv_grid_frame, text=f"{label}\n({start}-{end})", bg=bg_color, fg="white", font=("Segoe UI", 9, "bold"), width=18, pady=6, relief="ridge").grid(row=0, column=col_idx, sticky="nsew")

        if not teacher:
            return

        teach_map = self.get_teacher_schedule_map(teacher)
        self.cur.execute("SELECT day, period_num, duty_type FROM base_duties WHERE teacher_name = ?", (teacher,))
        duty_map = {(r[0], r[1]): r[2] for r in self.cur.fetchall()}

        teach_count = round_count = break_count = free_count = 0

        for row_idx, day in enumerate(DAYS, start=1):
            tk.Label(self.tv_grid_frame, text=day, bg="#e9ecef", font=("Segoe UI", 10, "bold"), width=14, pady=12, relief="ridge").grid(row=row_idx, column=0, sticky="nsew")

            for col_idx, p in enumerate(periods, start=1):
                p_num, label, start, end, is_break = p
                if (day, p_num) in teach_map:
                    cls, subj, opt_grp = teach_map[(day, p_num)]
                    teach_count += 1
                    if opt_grp:
                        bg_c, fg_c = "#d1ecf1", "#0c5460"
                        cell_txt = f"{cls} [{opt_grp}]\n{subj}"
                    else:
                        bg_c, fg_c = "#d4edda", "#155724"
                        cell_txt = f"{cls}\n{subj}"
                    tk.Label(
                        self.tv_grid_frame,
                        text=cell_txt,
                        bg=bg_c,
                        fg=fg_c,
                        font=("Segoe UI", 9, "bold"),
                        relief="ridge",
                        pady=8
                    ).grid(row=row_idx, column=col_idx, sticky="nsew")
                elif (day, p_num) in duty_map:
                    d_type = duty_map[(day, p_num)]
                    if is_break:
                        break_count += 1
                        bg_c, fg_c = "#f8d7da", "#721c24"
                    else:
                        round_count += 1
                        bg_c, fg_c = "#fff3cd", "#856404"
                    tk.Label(
                        self.tv_grid_frame,
                        text=f"★ {d_type.upper()}",
                        bg=bg_c,
                        fg=fg_c,
                        font=("Segoe UI", 9, "bold"),
                        relief="ridge",
                        pady=8
                    ).grid(row=row_idx, column=col_idx, sticky="nsew")
                else:
                    if is_break:
                        tk.Label(self.tv_grid_frame, text="Break", bg="#f8f9fa", fg="#888", font=("Segoe UI", 8, "italic"), relief="ridge").grid(row=row_idx, column=col_idx, sticky="nsew")
                    else:
                        free_count += 1
                        tk.Label(self.tv_grid_frame, text="FREE", bg="white", fg="#777", font=("Segoe UI", 9), relief="ridge").grid(row=row_idx, column=col_idx, sticky="nsew")

        self.tv_summary_var.set(
            f"{teacher}  —  Teaching Periods: {teach_count}  |  Round Duties: {round_count}  |  Break Duties: {break_count}  |  Free Periods: {free_count}"
        )

    def print_teacher_timetables(self, all_teachers=False):
        teachers_to_print = self.get_list("teachers") if all_teachers else ([self.tv_teacher_var.get().strip()] if self.tv_teacher_var.get().strip() else [])
        if not teachers_to_print:
            messagebox.showinfo("Select Teacher", "Please select a teacher first.")
            return

        s_name = self.get_setting("session_name", "2026-27")
        periods = self.get_periods()
        header_cells = "<th>Day \\ Slot</th>" + "".join(
            f"<th>{p[1]}<br><small>{p[2]}-{p[3]}</small></th>" for p in periods
        )

        pages_html = ""
        for idx, teacher in enumerate(teachers_to_print):
            teach_map = self.get_teacher_schedule_map(teacher)
            self.cur.execute("SELECT day, period_num, duty_type FROM base_duties WHERE teacher_name = ?", (teacher,))
            duty_map = {(r[0], r[1]): r[2] for r in self.cur.fetchall()}

            teach_count = round_count = break_count = free_count = 0
            body_rows = ""

            for day in DAYS:
                row_html = f"<td><b>{day}</b></td>"
                for p in periods:
                    p_num, _, _, _, is_break = p
                    if (day, p_num) in teach_map:
                        cls, subj, opt_grp = teach_map[(day, p_num)]
                        teach_count += 1
                        if opt_grp:
                            row_html += f"<td style='background:#e6f7fa;'><b>{cls}</b> <small>[{opt_grp}]</small><br><small>{subj}</small></td>"
                        else:
                            row_html += f"<td style='background:#eef9f0;'><b>{cls}</b><br><small>{subj}</small></td>"
                    elif (day, p_num) in duty_map:
                        d_type = duty_map[(day, p_num)]
                        if is_break:
                            break_count += 1
                            bg = "#fdecea"
                        else:
                            round_count += 1
                            bg = "#fff9db"
                        row_html += f"<td style='background:{bg};'><b>{d_type.upper()}</b></td>"
                    else:
                        if is_break:
                            row_html += "<td style='background:#f4f4f4; color:#777;'>Break</td>"
                        else:
                            free_count += 1
                            row_html += "<td style='color:#888;'>FREE</td>"
                body_rows += f"<tr>{row_html}</tr>"

            page_break = "page-break-after: always;" if (all_teachers and idx < len(teachers_to_print) - 1) else ""
            pages_html += f"""
            <div style="{page_break} margin-bottom: 30px;">
                <h2>TEACHER WEEKLY TIMETABLE (SESSION {s_name})</h2>
                <p class="meta">
                    Teacher: <b>{teacher}</b> &nbsp;|&nbsp;
                    Teaching: <b>{teach_count}</b> &nbsp;|&nbsp;
                    Round Duty: <b>{round_count}</b> &nbsp;|&nbsp;
                    Break Duty: <b>{break_count}</b> &nbsp;|&nbsp;
                    Free Periods: <b>{free_count}</b>
                </p>
                <table>
                    <tr>{header_cells}</tr>
                    {body_rows}
                </table>
                <div class="sig">
                    <span>Teacher Signature</span>
                    <span>Timetable In-Charge</span>
                    <span>Principal Signature</span>
                </div>
            </div>
            """

        html = f"""
        <html>
        <head>
            <title>Teacher-Wise Weekly Timetable - Session {s_name}</title>
            <style>
                body {{ font-family: Arial, sans-serif; margin: 22px; }}
                h2 {{ text-align: center; margin-bottom: 4px; }}
                p.meta {{ text-align: center; margin-top: 0; margin-bottom: 14px; font-size: 13px; }}
                table {{ width: 100%; border-collapse: collapse; }}
                th, td {{ border: 1px solid #000; padding: 8px 6px; text-align: center; font-size: 12px; }}
                th {{ background-color: #eaeaea; }}
                .sig {{ margin-top: 40px; display: flex; justify-content: space-between; font-weight: bold; font-size: 12px; }}
            </style>
        </head>
        <body onload="window.print()">
            {pages_html}
        </body>
        </html>
        """
        out_path = os.path.abspath("print_teacher_timetable.html")
        with open(out_path, "w", encoding="utf-8") as f:
            f.write(html)
        webbrowser.open(f"file://{out_path}")

    # ==================== TAB 4: CLASS ALLOCATION, OPTIONAL GROUPS & CSV IMPORT ====================
    def build_allocations_tab(self):
        csv_bar = tk.LabelFrame(self.tab_allocations, text="Bulk Import from CSV / Excel (Supports Simultaneous Optional Subjects)", bg="#e8eef5", font=("Segoe UI", 10, "bold"), padx=12, pady=8)
        csv_bar.pack(fill="x", padx=15, pady=(10, 4))

        ttk.Button(csv_bar, text="Import from CSV File...", style="Action.TButton", command=self.import_allocations_csv).pack(side="left", padx=(0, 8))
        ttk.Button(csv_bar, text="Download Sample CSV Template", command=self.download_sample_csv).pack(side="left", padx=4)
        tk.Label(
            csv_bar,
            text="CSV Columns: Teacher, Class, Subject, Single_Periods, Double_Blocks, Optional_Group",
            bg="#e8eef5",
            fg="#1e3a5f",
            font=("Segoe UI", 9, "italic")
        ).pack(side="left", padx=12)

        form = tk.LabelFrame(self.tab_allocations, text="Add / Update Allocation (Give 2, 3, or more subjects the SAME 'Optional Group' name for a class to run them simultaneously)", bg="white", font=("Segoe UI", 10, "bold"), padx=10, pady=10)
        form.pack(fill="x", padx=15, pady=6)

        tk.Label(form, text="Teacher:", bg="white").grid(row=0, column=0, padx=3)
        self.alloc_teacher_cb = ttk.Combobox(form, width=15, state="readonly")
        self.alloc_teacher_cb.grid(row=0, column=1, padx=3)

        tk.Label(form, text="Class:", bg="white").grid(row=0, column=2, padx=3)
        self.alloc_class_cb = ttk.Combobox(form, width=9, state="readonly")
        self.alloc_class_cb.grid(row=0, column=3, padx=3)

        tk.Label(form, text="Subject:", bg="white").grid(row=0, column=4, padx=3)
        self.alloc_subj_cb = ttk.Combobox(form, width=14, state="readonly")
        self.alloc_subj_cb.grid(row=0, column=5, padx=3)

        tk.Label(form, text="Single:", bg="white").grid(row=0, column=6, padx=3)
        self.alloc_periods_var = tk.StringVar(value="4")
        tk.Entry(form, textvariable=self.alloc_periods_var, width=5).grid(row=0, column=7, padx=3)

        tk.Label(form, text="Double Lab:", bg="white").grid(row=0, column=8, padx=3)
        self.alloc_double_var = tk.StringVar(value="0")
        tk.Entry(form, textvariable=self.alloc_double_var, width=5).grid(row=0, column=9, padx=3)

        tk.Label(form, text="Optional Group:", bg="white", fg="#0c5460", font=("Segoe UI", 9, "bold")).grid(row=0, column=10, padx=3)
        self.alloc_opt_var = tk.StringVar(value="")
        opt_cb = ttk.Combobox(form, textvariable=self.alloc_opt_var, values=["", "Opt-1", "Opt-2", "Opt-3", "3rd-Lang", "Skill-Subj"], width=11)
        opt_cb.grid(row=0, column=11, padx=3)

        ttk.Button(form, text="Save", style="Action.TButton", command=self.save_allocation).grid(row=0, column=12, padx=6)
        ttk.Button(form, text="Delete", command=self.delete_allocation).grid(row=0, column=13, padx=3)

        self.alloc_summary_var = tk.StringVar(value="Total Allocated Periods: 0")
        tk.Label(self.tab_allocations, textvariable=self.alloc_summary_var, bg="#f4f6f9", fg="#1e3a5f", font=("Segoe UI", 10, "bold")).pack(anchor="w", padx=15, pady=4)

        cols = ("ID", "Teacher Name", "Class", "Subject", "Single Periods", "Double Lab Blocks", "Optional Group", "Class Slots/Wk")
        self.alloc_tree = ttk.Treeview(self.tab_allocations, columns=cols, show="headings")
        for col in cols:
            self.alloc_tree.heading(col, text=col)
            self.alloc_tree.column(col, width=125, anchor="center")
        self.alloc_tree.column("ID", width=50)
        self.alloc_tree.pack(fill="both", expand=True, padx=15, pady=8)
        self.alloc_tree.bind("<<TreeviewSelect>>", self.on_alloc_select)

    def on_alloc_select(self, event):
        sel = self.alloc_tree.selection()
        if not sel:
            return
        vals = self.alloc_tree.item(sel[0])["values"]
        self.alloc_teacher_cb.set(vals[1])
        self.alloc_class_cb.set(vals[2])
        self.alloc_subj_cb.set(vals[3])
        self.alloc_periods_var.set(str(vals[4]))
        self.alloc_double_var.set(str(vals[5]))
        opt_raw = str(vals[6])
        opt_val = "" if opt_raw == "Compulsory" else opt_raw.split(" (")[0]
        self.alloc_opt_var.set(opt_val)

    def download_sample_csv(self):
        file_path = filedialog.asksaveasfilename(
            title="Save Sample CSV Template",
            defaultextension=".csv",
            initialfile="sample_timetable_allocations.csv",
            filetypes=[("CSV Files", "*.csv")]
        )
        if not file_path:
            return

        sample_rows = [
            ["Teacher", "Class", "Subject", "Single_Periods", "Double_Blocks", "Optional_Group"],
            ["Mr. Sharma", "IX-A", "English", "6", "0", ""],
            ["Ms. Verma", "IX-A", "Mathematics", "7", "0", ""],
            ["Mrs. Gupta", "IX-A", "Science", "4", "1", ""],
            ["Mr. Das", "IX-A", "Sanskrit", "4", "0", "Opt-1"],
            ["Ms. Nair", "IX-A", "French", "4", "0", "Opt-1"],
            ["Mr. Singh", "IX-A", "AI / Computer", "4", "0", "Opt-1"],
            ["Mrs. Roy", "X-A", "Hindi", "4", "0", "Opt-2"],
            ["Mr. Mehta", "X-A", "Sanskrit", "4", "0", "Opt-2"],
        ]
        try:
            with open(file_path, "w", newline="", encoding="utf-8-sig") as f:
                writer = csv.writer(f)
                writer.writerows(sample_rows)
            messagebox.showinfo(
                "Template Saved",
                f"Sample CSV template saved to:\n{file_path}\n\n"
                "Subjects sharing the same Class + Optional_Group (e.g., Opt-1) will run simultaneously in the same period with their respective teachers."
            )
        except Exception as e:
            messagebox.showerror("Error", f"Could not save template:\n{e}")

    def import_allocations_csv(self):
        file_path = filedialog.askopenfilename(
            title="Select Timetable Allocations CSV File",
            filetypes=[("CSV Files", "*.csv"), ("All Files", "*.*")]
        )
        if not file_path:
            return

        imported_count = 0
        new_teachers = 0
        new_classes = 0
        new_subjects = 0
        skipped_rows = []

        try:
            with open(file_path, "r", encoding="utf-8-sig", errors="replace") as f:
                reader = csv.reader(f)
                rows = list(reader)

            if not rows:
                messagebox.showwarning("Empty File", "The selected CSV file is empty.")
                return

            first_row_lower = [c.strip().lower() for c in rows[0]]
            start_idx = 1 if ("teacher" in first_row_lower[0] or "staff" in first_row_lower[0] or "name" in first_row_lower[0]) else 0

            for line_num, row in enumerate(rows[start_idx:], start=start_idx + 1):
                if not row or all(not cell.strip() for cell in row):
                    continue
                if len(row) < 3:
                    skipped_rows.append(f"Row {line_num}: Fewer than 3 columns")
                    continue

                teacher = row[0].strip()
                cls = row[1].strip()
                subj = row[2].strip()
                single_raw = row[3].strip() if len(row) >= 4 and row[3].strip() else "0"
                double_raw = row[4].strip() if len(row) >= 5 and row[4].strip() else "0"
                opt_group = row[5].strip() if len(row) >= 6 else ""

                if not (teacher and cls and subj):
                    skipped_rows.append(f"Row {line_num}: Blank teacher, class, or subject")
                    continue

                try:
                    s_count = int(float(single_raw))
                    d_count = int(float(double_raw))
                    if s_count < 0 or d_count < 0 or (s_count == 0 and d_count == 0):
                        raise ValueError
                except ValueError:
                    skipped_rows.append(f"Row {line_num}: Invalid single/double period count")
                    continue

                self.cur.execute("INSERT OR IGNORE INTO teachers (name) VALUES (?)", (teacher,))
                if self.cur.rowcount > 0:
                    new_teachers += 1

                self.cur.execute("INSERT OR IGNORE INTO classes (name) VALUES (?)", (cls,))
                if self.cur.rowcount > 0:
                    new_classes += 1

                self.cur.execute("INSERT OR IGNORE INTO subjects (name) VALUES (?)", (subj,))
                if self.cur.rowcount > 0:
                    new_subjects += 1

                self.cur.execute("""
                    INSERT INTO teacher_allocations (teacher_name, class_name, subject_name, periods_per_week, double_periods, optional_group)
                    VALUES (?, ?, ?, ?, ?, ?)
                    ON CONFLICT(teacher_name, class_name, subject_name)
                    DO UPDATE SET periods_per_week = excluded.periods_per_week, double_periods = excluded.double_periods, optional_group = excluded.optional_group
                """, (teacher, cls, subj, s_count, d_count, opt_group))
                imported_count += 1

            self.conn.commit()
            self.refresh_all_data()

            summary_msg = (
                f"CSV Import Completed!\n\n"
                f"• Allocations Imported / Updated: {imported_count}\n"
                f"• New Teachers Added: {new_teachers}\n"
                f"• New Classes Added: {new_classes}\n"
                f"• New Subjects Added: {new_subjects}\n"
            )
            if skipped_rows:
                summary_msg += f"\nSkipped {len(skipped_rows)} row(s):\n" + "\n".join(skipped_rows[:6])

            messagebox.showinfo("Import Summary", summary_msg)

        except Exception as e:
            messagebox.showerror("CSV Import Error", f"Failed to read CSV file:\n{e}")

    def save_allocation(self):
        t = self.alloc_teacher_cb.get().strip()
        c = self.alloc_class_cb.get().strip()
        s = self.alloc_subj_cb.get().strip()
        opt_grp = self.alloc_opt_var.get().strip()
        try:
            s_cnt = int(self.alloc_periods_var.get().strip() or "0")
            d_cnt = int(self.alloc_double_var.get().strip() or "0")
            if s_cnt < 0 or d_cnt < 0 or (s_cnt == 0 and d_cnt == 0):
                raise ValueError
        except ValueError:
            messagebox.showerror("Invalid Number", "Enter valid non-negative integers (at least 1 single period or 1 double block).")
            return

        if not (t and c and s):
            messagebox.showwarning("Missing Input", "Select Teacher, Class, and Subject.")
            return

        self.cur.execute("""
            INSERT INTO teacher_allocations (teacher_name, class_name, subject_name, periods_per_week, double_periods, optional_group)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(teacher_name, class_name, subject_name)
            DO UPDATE SET periods_per_week = excluded.periods_per_week, double_periods = excluded.double_periods, optional_group = excluded.optional_group
        """, (t, c, s, s_cnt, d_cnt, opt_grp))
        self.conn.commit()
        self.load_allocations_table()

    def delete_allocation(self):
        sel = self.alloc_tree.selection()
        if not sel:
            return
        alloc_id = self.alloc_tree.item(sel[0])["values"][0]
        self.cur.execute("DELETE FROM teacher_allocations WHERE id = ?", (alloc_id,))
        self.conn.commit()
        self.load_allocations_table()

    def load_allocations_table(self):
        for item in self.alloc_tree.get_children():
            self.alloc_tree.delete(item)
        self.cur.execute("""
            SELECT id, teacher_name, class_name, subject_name, periods_per_week, COALESCE(double_periods, 0), COALESCE(optional_group, '')
            FROM teacher_allocations ORDER BY class_name, optional_group, teacher_name
        """)
        rows = self.cur.fetchall()
        opt_group_counts = {}
        for r in rows:
            if r[6]:
                opt_group_counts.setdefault((r[2], r[6]), 0)
                opt_group_counts[(r[2], r[6])] += 1

        for row in rows:
            tot_p = row[4] + (2 * row[5])
            grp_display = f"{row[6]} ({opt_group_counts.get((row[2], row[6]), 1)} parallel)" if row[6] else "Compulsory"
            self.alloc_tree.insert("", tk.END, values=(row[0], row[1], row[2], row[3], row[4], row[5], grp_display, tot_p))

        self.alloc_summary_var.set(
            f"Total Allocation Entries: {len(rows)}  |  Active Simultaneous Optional Groups: {len(opt_group_counts)}"
        )

    # ==================== BASE TIMETABLE & AUTO-GENERATOR ====================
    def build_base_timetable_grid(self):
        for widget in self.tt_grid_frame.winfo_children():
            widget.destroy()
        self.grid_widgets.clear()
        self.base_duty_widgets.clear()

        classes = self.get_list("classes")
        periods = self.get_periods()
        teachers = [""] + self.get_list("teachers")
        subjects = [""] + self.get_list("subjects")

        tk.Label(self.tt_grid_frame, text="Class / Duty", bg="#1e3a5f", fg="white", font=("Segoe UI", 10, "bold"), width=15, pady=8, relief="ridge").grid(row=0, column=0, sticky="nsew")

        for col_idx, p in enumerate(periods, start=1):
            p_num, label, start, end, is_break = p
            bg_color = "#d9534f" if is_break else "#1e3a5f"
            header_txt = f"{label}\n({start}-{end})"
            tk.Label(self.tt_grid_frame, text=header_txt, bg=bg_color, fg="white", font=("Segoe UI", 9, "bold"), width=22, pady=6, relief="ridge").grid(row=0, column=col_idx, sticky="nsew")

        tk.Label(self.tt_grid_frame, text="ROUND / BREAK\nDUTY", bg="#fff3cd", fg="#856404", font=("Segoe UI", 9, "bold"), width=15, pady=6, relief="ridge").grid(row=1, column=0, sticky="nsew")

        for col_idx, p in enumerate(periods, start=1):
            p_num, label, start, end, is_break = p
            cell_bg = "#f8d7da" if is_break else "#fff3cd"
            duty_lbl = "Break Duty:" if is_break else "Round Duty:"
            cell = tk.Frame(self.tt_grid_frame, bg=cell_bg, relief="ridge", bd=1, padx=3, pady=3)
            cell.grid(row=1, column=col_idx, sticky="nsew")

            tk.Label(cell, text=duty_lbl, bg=cell_bg, font=("Segoe UI", 7, "bold")).pack(anchor="w")
            d_cb = ttk.Combobox(cell, values=teachers, width=19, state="readonly", font=("Segoe UI", 8))
            d_cb.pack(fill="x")
            self.base_duty_widgets[p_num] = d_cb

        for row_idx, cls in enumerate(classes, start=2):
            tk.Label(self.tt_grid_frame, text=cls, bg="#e9ecef", font=("Segoe UI", 10, "bold"), width=15, relief="ridge").grid(row=row_idx, column=0, sticky="nsew")

            for col_idx, p in enumerate(periods, start=1):
                p_num, label, start, end, is_break = p
                if is_break:
                    tk.Label(self.tt_grid_frame, text="RECESS / BREAK", bg="#f8d7da", fg="#721c24", font=("Segoe UI", 8, "bold"), relief="ridge").grid(row=row_idx, column=col_idx, sticky="nsew")
                else:
                    cell = tk.Frame(self.tt_grid_frame, bg="white", relief="ridge", bd=1, padx=3, pady=2)
                    cell.grid(row=row_idx, column=col_idx, sticky="nsew")

                    badge = tk.Label(cell, text="", bg="white", fg="#0c5460", font=("Segoe UI", 7, "bold"))
                    badge.pack(anchor="w")

                    t_cb = ttk.Combobox(cell, values=teachers, width=19, font=("Segoe UI", 8))
                    t_cb.pack(fill="x", pady=(0, 2))
                    s_cb = ttk.Combobox(cell, values=subjects, width=19, font=("Segoe UI", 8))
                    s_cb.pack(fill="x")

                    self.grid_widgets[(cls, p_num)] = (cell, t_cb, s_cb, badge)

        self.load_base_timetable_grid()
        self.update_session_lock_ui()

    def load_base_timetable_grid(self):
        day = self.tt_day_var.get()
        is_locked = self.get_setting("is_locked", "0") == "1"

        if is_locked:
            for (_, t_cb, s_cb, _) in self.grid_widgets.values():
                t_cb.config(state="normal")
                s_cb.config(state="normal")
            for d_cb in self.base_duty_widgets.values():
                d_cb.config(state="normal")

        for (cell, t_cb, s_cb, badge) in self.grid_widgets.values():
            t_cb.set("")
            s_cb.set("")
            badge.config(text="", bg="white")
            cell.config(bg="white")
        for d_cb in self.base_duty_widgets.values():
            d_cb.set("")

        self.cur.execute("SELECT class_name, period_num, teacher_name, subject_name, COALESCE(optional_group, '') FROM base_timetable WHERE day = ?", (day,))
        for cls, p_num, teacher, subject, opt_grp in self.cur.fetchall():
            if (cls, p_num) in self.grid_widgets:
                cell, t_cb, s_cb, badge = self.grid_widgets[(cls, p_num)]
                t_cb.set(teacher or "")
                s_cb.set(subject or "")
                if opt_grp or "|" in (teacher or ""):
                    lbl_txt = f"★ OPTIONAL [{opt_grp}]" if opt_grp else "★ PARALLEL OPTIONAL"
                    cell.config(bg="#d1ecf1")
                    badge.config(text=lbl_txt, bg="#d1ecf1")

        self.cur.execute("SELECT period_num, teacher_name FROM base_duties WHERE day = ?", (day,))
        for p_num, teacher in self.cur.fetchall():
            if p_num in self.base_duty_widgets:
                self.base_duty_widgets[p_num].set(teacher or "")

        if is_locked:
            for (_, t_cb, s_cb, _) in self.grid_widgets.values():
                t_cb.config(state="disabled")
                s_cb.config(state="disabled")
            for d_cb in self.base_duty_widgets.values():
                d_cb.config(state="disabled")

    def get_valid_double_pairs(self, all_periods):
        pairs = []
        for i in range(len(all_periods) - 1):
            p1 = all_periods[i]
            p2 = all_periods[i + 1]
            if p1[4] == 0 and p2[4] == 0:
                pairs.append((p1[0], p2[0]))
        return pairs

    def max_consecutive_run(self, teacher, day, candidate_p_nums, teacher_busy, teaching_p_nums):
        busy_today = {p for p in teaching_p_nums if (day, p, teacher) in teacher_busy}
        busy_today.update(candidate_p_nums)
        max_run = 0
        cur_run = 0
        for p in teaching_p_nums:
            if p in busy_today:
                cur_run += 1
                if cur_run > max_run:
                    max_run = cur_run
            else:
                cur_run = 0
        return max_run

    def auto_generate_base_timetable(self):
        if self.get_setting("is_locked", "0") == "1":
            messagebox.showwarning("Timetable Locked", "Unlock the Session Master Timetable first if you want to regenerate it.")
            return

        self.cur.execute("""
            SELECT teacher_name, class_name, subject_name, periods_per_week, COALESCE(double_periods, 0), COALESCE(optional_group, '')
            FROM teacher_allocations
        """)
        allocs = self.cur.fetchall()
        if not allocs:
            messagebox.showwarning("No Allocations", "Please allocate classes and periods to teachers in Tab 4 first.")
            return

        max_consec = int(self.max_consec_var.get())
        s_name = self.get_setting("session_name", "2026-27")
        if not messagebox.askyesno(
            "Generate Session Master Timetable",
            f"Generate the permanent Monday–Saturday Master Timetable for Session {s_name}?\n\n"
            f"Once generated, it stays fixed for the whole session unless you regenerate it.\n"
            f"• Max Consecutive Periods Limit: {max_consec}\n"
            f"• Simultaneous Optional Groups & Double Lab Blocks enabled\n\nContinue?"
        ):
            return

        periods = self.get_periods()
        teaching_p_nums = [p[0] for p in periods if p[4] == 0]
        break_p_nums = [p[0] for p in periods if p[4] == 1]
        double_pairs = self.get_valid_double_pairs(periods)
        all_teachers = self.get_list("teachers")

        compulsory_allocs = []
        opt_groups = {}
        teacher_total = {}

        for t, c, s, s_cnt, d_cnt, opt_grp in allocs:
            teacher_total[t] = teacher_total.get(t, 0) + s_cnt + (2 * d_cnt)
            if opt_grp:
                opt_groups.setdefault((c, opt_grp), []).append((t, s, s_cnt, d_cnt))
            else:
                compulsory_allocs.append((t, c, s, s_cnt, d_cnt))

        for (c, grp), members in opt_groups.items():
            seen_t = set()
            for t, _, _, _ in members:
                if t in seen_t:
                    messagebox.showerror(
                        "Invalid Optional Group",
                        f"Class {c} Optional Group '{grp}' has {t} assigned twice.\n"
                        f"Simultaneous optional subjects in the same period must be taught by DIFFERENT teachers."
                    )
                    return
                seen_t.add(t)

        double_tasks = []
        single_tasks = []

        for (c, grp), members in opt_groups.items():
            t_tuple = tuple(m[0] for m in members)
            s_tuple = tuple(m[1] for m in members)
            max_d = max(m[3] for m in members)
            max_s = max(m[2] for m in members)
            for _ in range(max_d):
                double_tasks.append((t_tuple, c, s_tuple, grp, True))
            for _ in range(max_s):
                single_tasks.append((t_tuple, c, s_tuple, grp, False))

        for t, c, s, s_cnt, d_cnt in compulsory_allocs:
            for _ in range(d_cnt):
                double_tasks.append(((t,), c, (s,), "", True))
            for _ in range(s_cnt):
                single_tasks.append(((t,), c, (s,), "", False))

        best_schedule = None
        best_score = None
        best_unplaced = None

        for attempt in range(45):
            schedule = {}
            teacher_busy = set()
            class_busy = set()
            class_subj_day_count = {}
            class_lab_days = set()

            d_pool = list(double_tasks)
            random.shuffle(d_pool)
            d_pool.sort(key=lambda item: (len(item[0]), max(teacher_total[t] for t in item[0])), reverse=True)

            s_pool = list(single_tasks)
            random.shuffle(s_pool)
            s_pool.sort(key=lambda item: (len(item[0]), max(teacher_total[t] for t in item[0])), reverse=True)

            unplaced = []

            for t_tuple, c, s_tuple, grp, _ in d_pool:
                subj_key = " | ".join(s_tuple)
                candidate_slots = []
                for d in DAYS:
                    for p1, p2 in double_pairs:
                        if (d, p1, c) in class_busy or (d, p2, c) in class_busy:
                            continue
                        if any((d, p1, t) in teacher_busy or (d, p2, t) in teacher_busy for t in t_tuple):
                            continue

                        max_run = max(self.max_consecutive_run(t, d, [p1, p2], teacher_busy, teaching_p_nums) for t in t_tuple)
                        violates_consec = 1 if max_run > max_consec else 0
                        same_day_lab = 1 if (d, c, subj_key) in class_lab_days else 0
                        subj_day = class_subj_day_count.get((d, c, subj_key), 0)
                        day_load = max(sum(1 for px in teaching_p_nums if (d, px, t) in teacher_busy) for t in t_tuple)
                        candidate_slots.append((violates_consec, same_day_lab, subj_day, max_run, day_load, random.random(), d, p1, p2))

                if candidate_slots:
                    candidate_slots.sort()
                    _, _, _, _, _, _, d, p1, p2 = candidate_slots[0]
                    lab_subjects = " | ".join(f"{s} (Lab)" if "lab" not in s.lower() and "practical" not in s.lower() else s for s in s_tuple)
                    joined_teachers = " | ".join(t_tuple)
                    schedule[(d, c, p1)] = (joined_teachers, lab_subjects, grp)
                    schedule[(d, c, p2)] = (joined_teachers, lab_subjects, grp)
                    for t in t_tuple:
                        teacher_busy.add((d, p1, t))
                        teacher_busy.add((d, p2, t))
                    class_busy.add((d, p1, c))
                    class_busy.add((d, p2, c))
                    class_lab_days.add((d, c, subj_key))
                    class_subj_day_count[(d, c, subj_key)] = class_subj_day_count.get((d, c, subj_key), 0) + 2
                else:
                    lbl = f"[{grp}] " if grp else ""
                    unplaced.append(f"{lbl}{' / '.join(t_tuple)} ({c} - {subj_key} [Double Block])")

            for t_tuple, c, s_tuple, grp, _ in s_pool:
                subj_key = " | ".join(s_tuple)
                candidate_slots = []
                for d in DAYS:
                    for p in teaching_p_nums:
                        if (d, p, c) in class_busy:
                            continue
                        if any((d, p, t) in teacher_busy for t in t_tuple):
                            continue

                        max_run = max(self.max_consecutive_run(t, d, [p], teacher_busy, teaching_p_nums) for t in t_tuple)
                        violates_consec = 1 if max_run > max_consec else 0
                        subj_day = class_subj_day_count.get((d, c, subj_key), 0)
                        day_load = max(sum(1 for px in teaching_p_nums if (d, px, t) in teacher_busy) for t in t_tuple)
                        candidate_slots.append((violates_consec, subj_day, max_run, day_load, random.random(), d, p))

                if candidate_slots:
                    candidate_slots.sort()
                    _, _, _, _, _, d, p = candidate_slots[0]
                    joined_teachers = " | ".join(t_tuple)
                    schedule[(d, c, p)] = (joined_teachers, subj_key, grp)
                    for t in t_tuple:
                        teacher_busy.add((d, p, t))
                    class_busy.add((d, p, c))
                    class_subj_day_count[(d, c, subj_key)] = class_subj_day_count.get((d, c, subj_key), 0) + 1
                else:
                    lbl = f"[{grp}] " if grp else ""
                    unplaced.append(f"{lbl}{' / '.join(t_tuple)} ({c} - {subj_key})")

            consec_overruns = 0
            for t in all_teachers:
                for d in DAYS:
                    if self.max_consecutive_run(t, d, [], teacher_busy, teaching_p_nums) > max_consec:
                        consec_overruns += 1

            score = (len(unplaced), consec_overruns)
            if best_score is None or score < best_score:
                best_schedule = schedule
                best_score = score
                best_unplaced = unplaced
            if score == (0, 0):
                break

        self.cur.execute("DELETE FROM base_timetable")
        for (d, c, p), (t_str, s_str, grp) in best_schedule.items():
            self.cur.execute("INSERT INTO base_timetable VALUES (?, ?, ?, ?, ?, ?)", (d, c, p, t_str, s_str, grp))

        self.cur.execute("DELETE FROM base_duties")
        duty_load = {t: 0 for t in all_teachers}

        for d in DAYS:
            busy_by_period = {p: set() for p in teaching_p_nums}
            for (day_k, cls_k, p_k), (t_str, _, _) in best_schedule.items():
                if day_k == d:
                    for t_item in self.split_parallel(t_str):
                        busy_by_period[p_k].add(t_item)

            for p_num in teaching_p_nums:
                free_t = [t for t in all_teachers if t not in busy_by_period[p_num]]
                if free_t:
                    free_t.sort(key=lambda t: (duty_load[t], random.random()))
                    chosen = free_t[0]
                    duty_load[chosen] += 1
                    self.cur.execute("INSERT INTO base_duties VALUES (?, ?, ?, ?)", (d, p_num, "Round Duty", chosen))

            for b_num in break_p_nums:
                prev_p, next_p = self.get_adjacent_teaching_periods(b_num, periods)
                eligible_break_teachers = []
                for t in all_teachers:
                    free_prev = (prev_p is None) or (t not in busy_by_period.get(prev_p, set()))
                    free_next = (next_p is None) or (t not in busy_by_period.get(next_p, set()))
                    if free_prev or free_next:
                        eligible_break_teachers.append(t)

                if eligible_break_teachers:
                    eligible_break_teachers.sort(key=lambda t: (duty_load[t], random.random()))
                    chosen = eligible_break_teachers[0]
                    duty_load[chosen] += 1
                    self.cur.execute("INSERT INTO base_duties VALUES (?, ?, ?, ?)", (d, b_num, "Break Duty", chosen))

        now_stamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
        self.set_setting("last_updated", now_stamp)
        self.set_setting("is_locked", "1")
        self.conn.commit()

        self.load_base_timetable_grid()
        self.load_teacher_weekly_grid()
        self.update_session_lock_ui()

        unplaced_cnt, overrun_cnt = best_score
        if unplaced_cnt > 0:
            msg = f"Session timetable generated & locked, but {unplaced_cnt} slot(s) could not fit:\n" + "\n".join(f"- {u}" for u in best_unplaced[:10])
            messagebox.showwarning("Partial Fit", msg)
        elif overrun_cnt > 0:
            messagebox.showinfo(
                "Session Timetable Generated & Locked",
                f"All periods, optional groups & lab blocks placed and locked for Session {s_name}!\n"
                f"Note: {overrun_cnt} teacher-day(s) exceeded {max_consec} consecutive periods due to heavy total load."
            )
        else:
            messagebox.showinfo(
                "Session Timetable Finalized & Locked",
                f"Master Timetable for Session {s_name} generated with ZERO clashes and automatically LOCKED!\n\n"
                f"It will remain fixed for the entire session. Use Tab 1 for daily substitutions."
            )

    def save_base_timetable_grid(self):
        if self.get_setting("is_locked", "0") == "1":
            messagebox.showwarning("Timetable Locked", "Unlock the Session Master Timetable first before saving changes.")
            return

        day = self.tt_day_var.get()
        periods = self.get_periods()
        period_type_map = {p[0]: p[4] for p in periods}

        self.cur.execute("SELECT class_name, period_num, teacher_name, COALESCE(optional_group, '') FROM base_timetable WHERE day = ?", (day,))
        existing_opt_map = {(r[0], r[1]): (r[2], r[3]) for r in self.cur.fetchall()}

        period_teacher_map = {}
        conflicts = []

        for (cls, p_num), (cell, t_cb, s_cb, badge) in self.grid_widgets.items():
            t_list = self.split_parallel(t_cb.get())
            for teacher in t_list:
                if (p_num, teacher) in period_teacher_map:
                    other_cls = period_teacher_map[(p_num, teacher)]
                    conflicts.append(f"Period {p_num}: {teacher} is assigned to both {other_cls} and {cls}")
                else:
                    period_teacher_map[(p_num, teacher)] = cls

        for p_num, d_cb in self.base_duty_widgets.items():
            d_teacher = d_cb.get().strip()
            if d_teacher and period_type_map.get(p_num) == 0:
                if (p_num, d_teacher) in period_teacher_map:
                    conflicts.append(f"Period {p_num}: {d_teacher} has Round Duty while teaching {period_teacher_map[(p_num, d_teacher)]}")

        if conflicts:
            if not messagebox.askyesno("Clash Detected", "Warnings found:\n\n" + "\n".join(conflicts) + "\n\nSave anyway?"):
                return

        self.cur.execute("DELETE FROM base_timetable WHERE day = ?", (day,))
        for (cls, p_num), (cell, t_cb, s_cb, badge) in self.grid_widgets.items():
            teacher = t_cb.get().strip()
            subject = s_cb.get().strip()
            if teacher or subject:
                prev_t, prev_grp = existing_opt_map.get((cls, p_num), ("", ""))
                opt_grp = prev_grp if prev_t == teacher else ("Optional" if "|" in teacher else "")
                self.cur.execute("INSERT INTO base_timetable VALUES (?, ?, ?, ?, ?, ?)", (day, cls, p_num, teacher, subject, opt_grp))

        self.cur.execute("DELETE FROM base_duties WHERE day = ?", (day,))
        for p_num, d_cb in self.base_duty_widgets.items():
            d_teacher = d_cb.get().strip()
            if d_teacher:
                d_type = "Break Duty" if period_type_map.get(p_num) == 1 else "Round Duty"
                self.cur.execute("INSERT INTO base_duties VALUES (?, ?, ?, ?)", (day, p_num, d_type, d_teacher))

        now_stamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
        self.set_setting("last_updated", now_stamp)
        self.conn.commit()
        self.load_base_timetable_grid()
        self.load_teacher_weekly_grid()
        self.update_session_lock_ui()
        messagebox.showinfo("Saved", f"Session timetable edits for {day} saved!")

    # ==================== TAB 5: TIME & BREAK SLOTS LOGIC ====================
    def build_timings_tab(self):
        form = tk.LabelFrame(self.tab_timings, text="Add / Update Period or Break Slot", bg="white", font=("Segoe UI", 10, "bold"), padx=15, pady=12)
        form.pack(fill="x", padx=15, pady=10)

        tk.Label(form, text="Slot Order #:", bg="white").grid(row=0, column=0, padx=5)
        self.p_num_var = tk.StringVar()
        tk.Entry(form, textvariable=self.p_num_var, width=8).grid(row=0, column=1, padx=5)

        tk.Label(form, text="Label (e.g. Period 1 / Lunch):", bg="white").grid(row=0, column=2, padx=5)
        self.p_label_var = tk.StringVar()
        tk.Entry(form, textvariable=self.p_label_var, width=20).grid(row=0, column=3, padx=5)

        tk.Label(form, text="Start Time:", bg="white").grid(row=0, column=4, padx=5)
        self.p_start_var = tk.StringVar(value="08:00")
        tk.Entry(form, textvariable=self.p_start_var, width=10).grid(row=0, column=5, padx=5)

        tk.Label(form, text="End Time:", bg="white").grid(row=0, column=6, padx=5)
        self.p_end_var = tk.StringVar(value="08:40")
        tk.Entry(form, textvariable=self.p_end_var, width=10).grid(row=0, column=7, padx=5)

        self.p_is_break_var = tk.IntVar()
        tk.Checkbutton(form, text="Is Break / Recess?", variable=self.p_is_break_var, bg="white").grid(row=0, column=8, padx=10)

        ttk.Button(form, text="Save Slot", style="Action.TButton", command=self.save_period_slot).grid(row=0, column=9, padx=8)
        ttk.Button(form, text="Delete Selected", command=self.delete_period_slot).grid(row=0, column=10, padx=5)

        cols = ("Order #", "Label", "Start Time", "End Time", "Type")
        self.period_tree = ttk.Treeview(self.tab_timings, columns=cols, show="headings")
        for col in cols:
            self.period_tree.heading(col, text=col)
            self.period_tree.column(col, width=150, anchor="center")
        self.period_tree.pack(fill="both", expand=True, padx=15, pady=10)
        self.period_tree.bind("<<TreeviewSelect>>", self.on_period_select)

    def save_period_slot(self):
        try:
            p_num = int(self.p_num_var.get().strip())
        except ValueError:
            messagebox.showerror("Invalid Input", "Slot Order # must be a number.")
            return

        label = self.p_label_var.get().strip()
        start = self.p_start_var.get().strip()
        end = self.p_end_var.get().strip()
        is_break = self.p_is_break_var.get()

        if not label:
            messagebox.showerror("Invalid Input", "Please enter a slot label.")
            return

        self.cur.execute("INSERT OR REPLACE INTO periods VALUES (?, ?, ?, ?, ?)", (p_num, label, start, end, is_break))
        self.conn.commit()
        self.refresh_all_data()

    def delete_period_slot(self):
        sel = self.period_tree.selection()
        if not sel:
            return
        p_num = self.period_tree.item(sel[0])["values"][0]
        self.cur.execute("DELETE FROM periods WHERE period_num = ?", (p_num,))
        self.conn.commit()
        self.refresh_all_data()

    def on_period_select(self, event):
        sel = self.period_tree.selection()
        if not sel:
            return
        vals = self.period_tree.item(sel[0])["values"]
        self.p_num_var.set(vals[0])
        self.p_label_var.set(vals[1])
        self.p_start_var.set(vals[2])
        self.p_end_var.set(vals[3])
        self.p_is_break_var.set(1 if "BREAK" in str(vals[4]) else 0)

    # ==================== TAB 6: MASTER DATA ====================
    def build_masters_tab(self):
        top_csv = tk.Frame(self.tab_masters, bg="#e8eef5", bd=1, relief="solid")
        top_csv.pack(fill="x", padx=25, pady=(12, 0))
        tk.Label(top_csv, text="Bulk Import Teachers, Classes, Subjects & Optional Allocations via CSV:", bg="#e8eef5", font=("Segoe UI", 9, "bold")).pack(side="left", padx=10, pady=8)
        ttk.Button(top_csv, text="Import from CSV...", command=self.import_allocations_csv).pack(side="left", padx=6)
        ttk.Button(top_csv, text="Download Sample CSV", command=self.download_sample_csv).pack(side="left", padx=4)

        container = tk.Frame(self.tab_masters, bg="#f4f6f9")
        container.pack(fill="both", expand=True, padx=15, pady=12)

        self.teacher_list = self.create_master_column(container, "Teachers", "teachers", 0)
        self.class_list = self.create_master_column(container, "Classes / Sections", "classes", 1)
        self.subject_list = self.create_master_column(container, "Subjects", "subjects", 2)

    def create_master_column(self, parent, title, table_name, col_idx):
        frame = tk.LabelFrame(parent, text=title, bg="white", font=("Segoe UI", 11, "bold"), padx=10, pady=10)
        frame.grid(row=0, column=col_idx, sticky="nsew", padx=10)
        parent.columnconfigure(col_idx, weight=1)
        parent.rowconfigure(0, weight=1)

        entry_var = tk.StringVar()
        entry = tk.Entry(frame, textvariable=entry_var, font=("Segoe UI", 10))
        entry.pack(fill="x", pady=(0, 5))

        btn_row = tk.Frame(frame, bg="white")
        btn_row.pack(fill="x", pady=(0, 8))

        lb = tk.Listbox(frame, font=("Segoe UI", 10))
        lb.pack(fill="both", expand=True)

        def add_item():
            val = entry_var.get().strip()
            if not val:
                return
            try:
                self.cur.execute(f"INSERT INTO {table_name} (name) VALUES (?)", (val,))
                self.conn.commit()
                entry_var.set("")
                self.refresh_all_data()
            except sqlite3.IntegrityError:
                messagebox.showwarning("Duplicate", f"'{val}' already exists in {title}.")

        def del_item():
            sel = lb.curselection()
            if not sel:
                return
            val = lb.get(sel[0])
            self.cur.execute(f"DELETE FROM {table_name} WHERE name = ?", (val,))
            self.conn.commit()
            self.refresh_all_data()

        ttk.Button(btn_row, text="Add", command=add_item).pack(side="left", expand=True, fill="x", padx=(0, 3))
        ttk.Button(btn_row, text="Remove", command=del_item).pack(side="right", expand=True, fill="x", padx=(3, 0))
        return lb

    # ==================== HELPER QUERIES & REFRESH ====================
    def get_list(self, table_name):
        self.cur.execute(f"SELECT name FROM {table_name} ORDER BY name")
        return [r[0] for r in self.cur.fetchall()]

    def get_periods(self):
        self.cur.execute("SELECT period_num, label, start_time, end_time, is_break FROM periods ORDER BY period_num")
        return self.cur.fetchall()

    def get_adjacent_teaching_periods(self, break_p_num, all_periods):
        idx = next((i for i, p in enumerate(all_periods) if p[0] == break_p_num), -1)
        prev_p = None
        next_p = None
        for i in range(idx - 1, -1, -1):
            if all_periods[i][4] == 0:
                prev_p = all_periods[i][0]
                break
        for i in range(idx + 1, len(all_periods)):
            if all_periods[i][4] == 0:
                next_p = all_periods[i][0]
                break
        return prev_p, next_p

    def refresh_all_data(self):
        teachers = self.get_list("teachers")
        classes = self.get_list("classes")
        subjects = self.get_list("subjects")
        periods = self.get_periods()

        self.session_name_var.set(self.get_setting("session_name", "2026-27"))

        for lb, items in [(self.teacher_list, teachers), (self.class_list, classes), (self.subject_list, subjects)]:
            lb.delete(0, tk.END)
            for item in items:
                lb.insert(tk.END, item)

        self.absent_listbox.delete(0, tk.END)
        self.no_arr_listbox.delete(0, tk.END)
        for t in teachers:
            self.absent_listbox.insert(tk.END, t)
            self.no_arr_listbox.insert(tk.END, t)

        teaching_periods = [f"{p[0]} - {p[1]}" for p in periods if p[4] == 0]
        all_slots = [f"{p[0]} - {p[1]}" for p in periods]

        self.man_period_cb["values"] = teaching_periods
        self.man_class_cb["values"] = classes
        self.man_absent_cb["values"] = teachers
        self.man_assign_cb["values"] = teachers
        self.man_subj_cb["values"] = subjects

        self.duty_slot_cb["values"] = all_slots
        self.duty_teacher_cb["values"] = teachers

        self.tv_teacher_cb["values"] = teachers
        if teachers and self.tv_teacher_var.get() not in teachers:
            self.tv_teacher_var.set(teachers[0])

        self.alloc_teacher_cb["values"] = teachers
        self.alloc_class_cb["values"] = classes
        self.alloc_subj_cb["values"] = subjects
        self.load_allocations_table()

        for item in self.period_tree.get_children():
            self.period_tree.delete(item)
        for p in periods:
            ptype = "BREAK / RECESS" if p[4] == 1 else "Teaching Period"
            self.period_tree.insert("", tk.END, values=(p[0], p[1], p[2], p[3], ptype))

        self.build_base_timetable_grid()
        self.load_teacher_weekly_grid()
        self.load_saved_arrangements()

    # ==================== DAILY ARRANGEMENTS & DUTIES ENGINE ====================
    def generate_arrangements(self):
        date_str = self.arr_date_var.get().strip()
        day = self.arr_day_var.get().strip()

        absent_teachers = {self.absent_listbox.get(i) for i in self.absent_listbox.curselection()}
        no_arr_teachers = {self.no_arr_listbox.get(i) for i in self.no_arr_listbox.curselection()}

        self.cur.execute("DELETE FROM arrangements WHERE date_str = ? AND is_manual = 0", (date_str,))
        self.cur.execute("SELECT period_num, class_name, absent_teacher, assigned_teacher FROM arrangements WHERE date_str = ? AND is_manual = 1", (date_str,))
        manual_entries = {(r[0], r[1], r[2]): r[3] for r in self.cur.fetchall()}

        self.cur.execute("SELECT class_name, period_num, teacher_name, subject_name, COALESCE(optional_group, '') FROM base_timetable WHERE day = ?", (day,))
        day_schedule = self.cur.fetchall()

        if not day_schedule:
            messagebox.showwarning("No Master Timetable", f"No session timetable found for {day}. Please generate or enter the Session Master Timetable in Tab 2 first.")
            return

        all_teachers = set(self.get_list("teachers"))
        all_periods = self.get_periods()
        teaching_periods = {p[0]: p for p in all_periods if p[4] == 0}
        break_periods = {p[0]: p for p in all_periods if p[4] == 1}

        busy_in_period = {p_num: set() for p_num in teaching_periods}
        daily_load = {t: 0 for t in all_teachers}

        for cls, p_num, t_str, s_str, _ in day_schedule:
            if p_num in busy_in_period:
                for t_item in self.split_parallel(t_str):
                    busy_in_period[p_num].add(t_item)
                    if t_item in daily_load:
                        daily_load[t_item] += 1

        for (p_num, cls, _), assigned_t in manual_entries.items():
            if p_num in busy_in_period and assigned_t:
                busy_in_period[p_num].add(assigned_t)
                if assigned_t in daily_load:
                    daily_load[assigned_t] += 1

        needed = []
        for cls, p_num, t_str, s_str, opt_grp in day_schedule:
            if p_num not in teaching_periods:
                continue
            t_list = self.split_parallel(t_str)
            s_list = self.split_parallel(s_str)
            for idx, t_item in enumerate(t_list):
                if t_item in absent_teachers and (p_num, cls, t_item) not in manual_entries:
                    subj_item = s_list[idx] if idx < len(s_list) else (s_list[0] if s_list else "")
                    if opt_grp:
                        subj_item = f"{subj_item} [{opt_grp}]"
                    needed.append((p_num, cls, t_item, subj_item))

        needed.sort(key=lambda x: x[0])

        for p_num, cls, absent_t, subj in needed:
            candidates = [
                t for t in all_teachers
                if t not in absent_teachers and t not in no_arr_teachers and t not in busy_in_period[p_num]
            ]
            if candidates:
                candidates.sort(key=lambda t: (daily_load[t], random.random()))
                chosen = candidates[0]
                busy_in_period[p_num].add(chosen)
                daily_load[chosen] += 1
            else:
                chosen = "UNASSIGNED (No Free Teacher)"

            self.cur.execute(
                "INSERT OR REPLACE INTO arrangements VALUES (?, ?, ?, ?, ?, ?, 0)",
                (date_str, p_num, cls, subj, absent_t, chosen)
            )

        self.cur.execute("DELETE FROM daily_duties WHERE date_str = ?", (date_str,))
        self.cur.execute("SELECT period_num, duty_type, teacher_name FROM base_duties WHERE day = ?", (day,))
        base_duty_map = {r[0]: (r[1], r[2]) for r in self.cur.fetchall()}

        for p_num in sorted(teaching_periods.keys()):
            base_t = base_duty_map.get(p_num, ("Round Duty", ""))[1]
            if base_t and base_t not in absent_teachers and base_t not in no_arr_teachers and base_t not in busy_in_period[p_num]:
                chosen = base_t
                note = "Regular Round Duty"
                busy_in_period[p_num].add(chosen)
            else:
                candidates = [
                    t for t in all_teachers
                    if t not in absent_teachers and t not in no_arr_teachers and t not in busy_in_period[p_num]
                ]
                if candidates:
                    candidates.sort(key=lambda t: (daily_load[t], random.random()))
                    chosen = candidates[0]
                    busy_in_period[p_num].add(chosen)
                    daily_load[chosen] += 1
                    note = f"Replaced {base_t}" if base_t else "Auto-Assigned Round Duty"
                else:
                    chosen = "UNASSIGNED"
                    note = "No Free Teacher"

            self.cur.execute("INSERT INTO daily_duties VALUES (?, ?, ?, ?, ?)", (date_str, p_num, "Round Duty", chosen, note))

        for b_num in sorted(break_periods.keys()):
            prev_p, next_p = self.get_adjacent_teaching_periods(b_num, all_periods)
            base_t = base_duty_map.get(b_num, ("Break Duty", ""))[1]

            def is_break_eligible(t):
                if t in absent_teachers or t in no_arr_teachers:
                    return False
                free_prev = (prev_p is None) or (t not in busy_in_period.get(prev_p, set()))
                free_next = (next_p is None) or (t not in busy_in_period.get(next_p, set()))
                return free_prev or free_next

            if base_t and is_break_eligible(base_t):
                chosen = base_t
                which_free = "Free Before Break" if (prev_p is None or chosen not in busy_in_period.get(prev_p, set())) else "Free After Break"
                note = f"Regular ({which_free})"
            else:
                candidates = [t for t in all_teachers if is_break_eligible(t)]
                if candidates:
                    candidates.sort(key=lambda t: (daily_load[t], random.random()))
                    chosen = candidates[0]
                    daily_load[chosen] += 1
                    which_free = "Free Before Break" if (prev_p is None or chosen not in busy_in_period.get(prev_p, set())) else "Free After Break"
                    note = f"Assigned ({which_free})"
                else:
                    chosen = "UNASSIGNED"
                    note = "No teacher free before/after break"

            self.cur.execute("INSERT INTO daily_duties VALUES (?, ?, ?, ?, ?)", (date_str, b_num, "Break Duty", chosen, note))

        self.conn.commit()
        self.load_saved_arrangements()
        messagebox.showinfo("Generated", f"Arrangements, Round Duties, and Break Duties updated for {date_str} ({day}).")

    def save_manual_arrangement(self):
        date_str = self.arr_date_var.get().strip()
        p_str = self.man_period_cb.get()
        cls = self.man_class_cb.get()
        absent_t = self.man_absent_cb.get()
        assigned_t = self.man_assign_cb.get()
        subj = self.man_subj_cb.get()

        if not (date_str and p_str and cls and assigned_t):
            messagebox.showwarning("Missing Fields", "Select Period, Class, and Substitute Teacher.")
            return

        p_num = int(p_str.split(" - ")[0])
        self.cur.execute(
            "INSERT OR REPLACE INTO arrangements VALUES (?, ?, ?, ?, ?, ?, 1)",
            (date_str, p_num, cls, subj, absent_t, assigned_t)
        )
        self.conn.commit()
        self.load_saved_arrangements()

    def save_manual_duty(self):
        date_str = self.arr_date_var.get().strip()
        slot_str = self.duty_slot_cb.get()
        teacher = self.duty_teacher_cb.get()
        if not (date_str and slot_str and teacher):
            messagebox.showwarning("Missing Fields", "Select Slot and Duty Teacher.")
            return

        p_num = int(slot_str.split(" - ")[0])
        periods = {p[0]: p for p in self.get_periods()}
        is_break = periods[p_num][4] == 1
        duty_type = "Break Duty" if is_break else "Round Duty"

        note = "Manual Override"
        if is_break:
            day = self.arr_day_var.get().strip()
            self.cur.execute("SELECT period_num, teacher_name FROM base_timetable WHERE day = ?", (day,))
            busy = {r[0]: set() for r in periods.values()}
            for pn, tn in self.cur.fetchall():
                if pn in busy and tn:
                    for t_item in self.split_parallel(tn):
                        busy[pn].add(t_item)
            prev_p, next_p = self.get_adjacent_teaching_periods(p_num, self.get_periods())
            free_prev = (prev_p is None) or (teacher not in busy.get(prev_p, set()))
            free_next = (next_p is None) or (teacher not in busy.get(next_p, set()))
            if not (free_prev or free_next):
                note = "Manual (Warning: Busy before & after break)"
            else:
                note = "Manual (Verified free adjacent period)"

        self.cur.execute("INSERT OR REPLACE INTO daily_duties VALUES (?, ?, ?, ?, ?)", (date_str, p_num, duty_type, teacher, note))
        self.conn.commit()
        self.load_saved_arrangements()

    def load_saved_arrangements(self):
        date_str = self.arr_date_var.get().strip()
        for item in self.arr_tree.get_children():
            self.arr_tree.delete(item)
        for item in self.duty_tree.get_children():
            self.duty_tree.delete(item)

        periods = {p[0]: p for p in self.get_periods()}

        self.cur.execute(
            "SELECT period_num, class_name, subject_name, absent_teacher, assigned_teacher, is_manual FROM arrangements WHERE date_str = ? ORDER BY period_num, class_name",
            (date_str,)
        )
        for p_num, cls, subj, absent_t, assigned_t, is_manual in self.cur.fetchall():
            p_info = periods.get(p_num, (p_num, f"Period {p_num}", "", "", 0))
            time_str = f"{p_info[2]} - {p_info[3]}"
            mode_str = "Manual" if is_manual else "Auto"
            self.arr_tree.insert("", tk.END, values=(p_info[1], time_str, cls, subj, absent_t, assigned_t, mode_str))

        self.cur.execute(
            "SELECT period_num, duty_type, teacher_name, note FROM daily_duties WHERE date_str = ? ORDER BY period_num",
            (date_str,)
        )
        for p_num, d_type, teacher, note in self.cur.fetchall():
            p_info = periods.get(p_num, (p_num, f"Slot {p_num}", "", "", 0))
            time_str = f"{p_info[2]} - {p_info[3]}"
            self.duty_tree.insert("", tk.END, values=(p_info[1], time_str, d_type, teacher, note))

    def on_arr_row_select(self, event):
        sel = self.arr_tree.selection()
        if not sel:
            return
        vals = self.arr_tree.item(sel[0])["values"]
        for item in self.man_period_cb["values"]:
            if item.endswith(str(vals[0])):
                self.man_period_cb.set(item)
                break
        self.man_class_cb.set(vals[2])
        self.man_subj_cb.set(vals[3])
        self.man_absent_cb.set(vals[4])
        if vals[5] in self.man_assign_cb["values"]:
            self.man_assign_cb.set(vals[5])

    def on_duty_row_select(self, event):
        sel = self.duty_tree.selection()
        if not sel:
            return
        vals = self.duty_tree.item(sel[0])["values"]
        for item in self.duty_slot_cb["values"]:
            if item.endswith(str(vals[0])):
                self.duty_slot_cb.set(item)
                break
        if vals[3] in self.duty_teacher_cb["values"]:
            self.duty_teacher_cb.set(vals[3])

    def delete_arrangement_row(self):
        sel = self.arr_tree.selection()
        if not sel:
            return
        vals = self.arr_tree.item(sel[0])["values"]
        date_str = self.arr_date_var.get().strip()
        self.cur.execute("SELECT period_num FROM periods WHERE label = ?", (vals[0],))
        row = self.cur.fetchone()
        if row:
            self.cur.execute(
                "DELETE FROM arrangements WHERE date_str = ? AND period_num = ? AND class_name = ? AND absent_teacher = ?",
                (date_str, row[0], vals[2], vals[4])
            )
            self.conn.commit()
            self.load_saved_arrangements()

    # ==================== PRINTING / HTML EXPORT ====================
    def print_arrangements(self):
        date_str = self.arr_date_var.get().strip()
        day = self.arr_day_var.get().strip()
        s_name = self.get_setting("session_name", "2026-27")
        arr_rows = [self.arr_tree.item(i)["values"] for i in self.arr_tree.get_children()]
        duty_rows = [self.duty_tree.item(i)["values"] for i in self.duty_tree.get_children()]

        if not arr_rows and not duty_rows:
            messagebox.showinfo("Nothing to Print", "No arrangements or duties found for this date.")
            return

        arr_html = "".join(
            f"<tr><td>{r[0]}</td><td>{r[1]}</td><td><b>{r[2]}</b></td><td>{r[3]}</td><td>{r[4]}</td><td><b>{r[5]}</b></td></tr>"
            for r in arr_rows
        ) or "<tr><td colspan='6'>No Class Substitutions Today</td></tr>"

        duty_html = "".join(
            f"<tr><td>{r[0]}</td><td>{r[1]}</td><td><b>{r[2]}</b></td><td><b>{r[3]}</b></td><td>{r[4]}</td></tr>"
            for r in duty_rows
        ) or "<tr><td colspan='5'>No Duties Recorded</td></tr>"

        html = f"""
        <html>
        <head>
            <title>Daily Arrangement & Duty Sheet - {date_str}</title>
            <style>
                body {{ font-family: Arial, sans-serif; margin: 25px; }}
                h2 {{ text-align: center; margin-bottom: 4px; }}
                h3 {{ margin-top: 22px; margin-bottom: 6px; border-bottom: 1px solid #333; padding-bottom: 3px; }}
                p.meta {{ text-align: center; margin-top: 0; color: #333; }}
                table {{ width: 100%; border-collapse: collapse; margin-top: 8px; }}
                th, td {{ border: 1px solid #000; padding: 7px 9px; text-align: center; font-size: 12.5px; }}
                th {{ background-color: #eaeaea; }}
                .sig {{ margin-top: 45px; display: flex; justify-content: space-between; font-weight: bold; }}
            </style>
        </head>
        <body onload="window.print()">
            <h2>DAILY TEACHER ARRANGEMENT, ROUND & BREAK DUTY SHEET</h2>
            <p class="meta">Session: <b>{s_name}</b> &nbsp;|&nbsp; Date: <b>{date_str}</b> &nbsp;|&nbsp; Day: <b>{day}</b></p>

            <h3>1. Class Substitution Arrangements</h3>
            <table>
                <tr>
                    <th>Period</th>
                    <th>Timing</th>
                    <th>Class</th>
                    <th>Subject</th>
                    <th>Absent Teacher</th>
                    <th>Substitute Teacher</th>
                </tr>
                {arr_html}
            </table>

            <h3>2. School Round Duty & Break Supervision Roster</h3>
            <table>
                <tr>
                    <th>Slot</th>
                    <th>Timing</th>
                    <th>Duty Type</th>
                    <th>Assigned Teacher</th>
                    <th>Remarks</th>
                </tr>
                {duty_html}
            </table>

            <div class="sig">
                <span>Timetable In-Charge Signature</span>
                <span>Principal Signature</span>
            </div>
        </body>
        </html>
        """
        out_path = os.path.abspath("print_arrangements.html")
        with open(out_path, "w", encoding="utf-8") as f:
            f.write(html)
        webbrowser.open(f"file://{out_path}")

    def print_master_timetable(self):
        day = self.tt_day_var.get()
        s_name = self.get_setting("session_name", "2026-27")
        classes = self.get_list("classes")
        periods = self.get_periods()

        self.cur.execute("SELECT class_name, period_num, teacher_name, subject_name, COALESCE(optional_group, '') FROM base_timetable WHERE day = ?", (day,))
        tt_map = {(r[0], r[1]): (r[2], r[3], r[4]) for r in self.cur.fetchall()}

        self.cur.execute("SELECT period_num, duty_type, teacher_name FROM base_duties WHERE day = ?", (day,))
        duty_map = {r[0]: (r[1], r[2]) for r in self.cur.fetchall()}

        header_cells = "<th>Class / Duty</th>" + "".join(
            f"<th>{p[1]}<br><small>{p[2]}-{p[3]}</small></th>" for p in periods
        )

        duty_row_html = "<tr style='background:#fff8dc;'><td><b>ROUND / BREAK DUTY</b></td>"
        for p in periods:
            d_type, d_teacher = duty_map.get(p[0], ("Break Duty" if p[4] == 1 else "Round Duty", "-"))
            duty_row_html += f"<td><small>{d_type}</small><br><b>{d_teacher or '-'}</b></td>"
        duty_row_html += "</tr>"

        body_rows = duty_row_html
        for cls in classes:
            row_html = f"<td><b>{cls}</b></td>"
            for p in periods:
                if p[4] == 1:
                    row_html += "<td style='background:#f2f2f2;'>BREAK</td>"
                else:
                    t_str, s_str, opt_grp = tt_map.get((cls, p[0]), ("", "", ""))
                    if t_str or s_str:
                        t_list = self.split_parallel(t_str)
                        s_list = self.split_parallel(s_str)
                        if len(t_list) > 1 or opt_grp:
                            pairs = [
                                f"<b>{s_list[i] if i < len(s_list) else ''}</b> ({t_list[i]})"
                                for i in range(max(len(t_list), len(s_list)))
                            ]
                            badge_html = f"<small style='color:#0c5460;'>[{opt_grp or 'OPT'}]</small><br>"
                            row_html += f"<td style='background:#e6f7fa;'>{badge_html}{'<br>'.join(pairs)}</td>"
                        else:
                            row_html += f"<td><b>{s_str}</b><br><small>{t_str}</small></td>"
                    else:
                        row_html += "<td>-</td>"
            body_rows += f"<tr>{row_html}</tr>"

        html = f"""
        <html>
        <head>
            <title>Session Master Timetable - {day}</title>
            <style>
                body {{ font-family: Arial, sans-serif; margin: 20px; }}
                h2 {{ text-align: center; margin-bottom: 4px; }}
                p.meta {{ text-align: center; margin-top: 0; margin-bottom: 12px; font-size: 13px; }}
                table {{ width: 100%; border-collapse: collapse; }}
                th, td {{ border: 1px solid #000; padding: 6px; text-align: center; font-size: 11.5px; }}
                th {{ background-color: #eaeaea; }}
            </style>
        </head>
        <body onload="window.print()">
            <h2>SESSION MASTER CLASS TIMETABLE & DUTIES (SESSION {s_name})</h2>
            <p class="meta">Day: <b>{day.upper()}</b></p>
            <table>
                <tr>{header_cells}</tr>
                {body_rows}
            </table>
        </body>
        </html>
        """
        out_path = os.path.abspath("print_master_timetable.html")
        with open(out_path, "w", encoding="utf-8") as f:
            f.write(html)
        webbrowser.open(f"file://{out_path}")


if __name__ == "__main__":
    root = tk.Tk()
    app = TimetableApp(root)
    root.mainloop()

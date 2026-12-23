"""Shared chart layout and axis controls."""
import tkinter as tk
from tkinter import messagebox, ttk
from config.languages import language_manager


def embed_chart(window, ax, data, x_col, y_col, title, summary):
    """Mount a figure and its range panel in a scatter, moving-window or LOWESS window."""
    from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg, NavigationToolbar2Tk

    body = tk.Frame(window, bg="white")
    body.pack(fill="both", expand=True, padx=10, pady=10)
    header = tk.Frame(body, bg="white")
    header.pack(fill="x", pady=(0, 10))
    panel = ttk.Frame(body, padding=12)
    panel.pack(side="right", fill="y")
    chart = tk.Frame(body, bg="white")
    chart.pack(fill="both", expand=True)

    def toggle_panel():
        if panel.winfo_manager():
            panel.pack_forget()
            toggle.configure(text="Show Panel")
        else:
            panel.pack(side="right", fill="y", before=chart)
            toggle.configure(text="Hide Panel")

    toggle = ttk.Button(header, text="Hide Panel", command=toggle_panel)
    toggle.pack(side="right")
    info = tk.Label(header, text=summary, bg="white", fg="#475569", anchor="w", justify="left")
    info.pack(side="left", fill="x", expand=True, padx=(0, 8))
    info.bind("<Configure>", lambda event: info.configure(wraplength=max(1, event.width - 6)))

    canvas = FigureCanvasTkAgg(ax.figure, chart)
    canvas.draw()
    NavigationToolbar2Tk(canvas, chart).update()
    canvas.get_tk_widget().pack(fill="both", expand=True)
    canvas.axis_controller = AxisLengthController(panel, ax, canvas, data, x_col, y_col, title)


class AxisLengthController:
    """Shared range, reset, data and save controls for embedded figures."""

    def __init__(self, parent, ax, canvas, chart_data, x_col, y_col, title="Chart"):
        self.ax = ax
        self.canvas = canvas
        self.x_col = x_col
        self.y_col = y_col
        self.chart_data = chart_data  # 保存数据引用
        self.parent_root = parent.winfo_toplevel()  # 顶层窗口引用

        # 获取当前轴范围
        self.current_xlim = list(ax.get_xlim())
        self.current_ylim = list(ax.get_ylim())

        # 创建输入控件
        self.create_input_controls(parent, title)

    def create_input_controls(self, parent, title):
        self.initial_xlim = tuple(self.current_xlim)
        self.initial_ylim = tuple(self.current_ylim)
        parent.columnconfigure((0, 1), weight=1)
        ttk.Label(parent, text=title, font=("Segoe UI", 12, "bold")).grid(
            row=0, column=0, columnspan=2, sticky="w", pady=(0, 8))

        box = ttk.LabelFrame(parent, text="Axis Range", padding=6)
        box.grid(row=1, column=0, columnspan=2, sticky="ew")
        for col, name in enumerate(("Min", "Max"), 1):
            box.columnconfigure(col, weight=1)
            ttk.Label(box, text=name).grid(row=0, column=col)

        def entry_row(row, axis, limits):
            ttk.Label(box, text=axis).grid(row=row, column=0)
            entries = []
            for col, value in enumerate(limits, 1):
                entry = ttk.Entry(box, width=13)
                entry.grid(row=row, column=col, padx=3, pady=2, sticky="ew")
                entry.insert(0, f"{value:.12g}")
                entries.append(entry)
            return entries

        self.x_min_entry, self.x_max_entry = entry_row(1, "X", self.initial_xlim)
        self.y_min_entry, self.y_max_entry = entry_row(2, "Y", self.initial_ylim)
        ttk.Button(box, text="Apply Range", command=self.apply_range).grid(
            row=3, column=0, columnspan=3, sticky="ew", pady=(5, 0))
        ttk.Button(parent, text="Reset Settings", command=self.reset_range).grid(
            row=2, column=0, columnspan=2, sticky="ew", pady=8)
        ttk.Button(parent, text="View Data", command=self._view_data).grid(
            row=3, column=0, sticky="ew", padx=(0, 6))
        ttk.Button(parent, text="Save Chart", command=self._save_chart).grid(
            row=3, column=1, sticky="ew")

    def reset_range(self):
        self.ax.set_xlim(self.initial_xlim)
        self.ax.set_ylim(self.initial_ylim)
        self.current_xlim = list(self.initial_xlim)
        self.current_ylim = list(self.initial_ylim)
        entries = (self.x_min_entry, self.x_max_entry, self.y_min_entry, self.y_max_entry)
        for entry, value in zip(entries, self.initial_xlim + self.initial_ylim):
            entry.delete(0, tk.END)
            entry.insert(0, f"{value:.12g}")
        self.canvas.draw_idle()

    def _save_chart(self):
        """保存图表为图片"""
        try:
            from tkinter import filedialog, messagebox
            file_path = filedialog.asksaveasfilename(
                title='Save Chart Image',
                defaultextension=".png",
                filetypes=[
                    ("PNG files", "*.png"),
                    ("PDF files", "*.pdf"),
                    ("SVG files", "*.svg"),
                    ("All files", "*.*")
                ]
            )
            if file_path:
                self.canvas.figure.savefig(file_path, dpi=300, bbox_inches='tight')
                messagebox.showinfo("Success", f"Chart saved to:\n{file_path}")
        except Exception as e:
            from tkinter import messagebox
            messagebox.showerror("Error", f"Save failed: {str(e)}")

    def _view_data(self):
        """弹出数据浏览窗口"""
        try:
            from tksheet import Sheet
            import tkinter as tk

            popup = tk.Toplevel(self.parent_root)
            popup.title(f"Data View  —  {self.x_col} vs {self.y_col}  ({len(self.chart_data)} rows)")
            popup.geometry("800x500")
            popup.configure(bg='white')

            # 顶部信息栏 + Export 按钮
            top_bar = tk.Frame(popup, bg='white')
            top_bar.pack(fill=tk.X, padx=10, pady=(8, 2))

            tk.Label(
                top_bar,
                text=f"Rows: {len(self.chart_data)}    Columns: {len(self.chart_data.columns)}",
                font=('Arial', 9), fg='#666666', bg='white'
            ).pack(side=tk.LEFT)

            def export_data():
                from tkinter import filedialog, messagebox
                file_path = filedialog.asksaveasfilename(
                    title='Export Data',
                    defaultextension=".csv",
                    filetypes=[("CSV files", "*.csv"), ("Excel files", "*.xlsx"), ("All files", "*.*")]
                )
                if file_path:
                    if file_path.endswith('.xlsx'):
                        self.chart_data.to_excel(file_path, index=False)
                    else:
                        self.chart_data.to_csv(file_path, index=False, encoding='utf-8-sig')
                    messagebox.showinfo("Success", f"Saved to:\n{file_path}")

            export_btn = tk.Button(
                top_bar,
                text="Export",
                command=export_data,
                bg='#3b82f6', fg='white',
                font=('Arial', 9, 'bold'),
                cursor='hand2', padx=12, pady=2,
                relief=tk.FLAT, bd=0
            )
            export_btn.pack(side=tk.RIGHT)

            sheet_frame = tk.Frame(popup, bg='white')
            sheet_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=(0, 10))

            sheet = Sheet(sheet_frame, font=('Arial', 9, 'normal'),
                         header_font=('Arial', 9, 'bold'), row_height=22, column_width=120)
            sheet.enable_bindings(('single_select', 'drag_select', 'column_width_resize',
                                   'double_click_column_resize', 'arrowkeys', 'copy'))
            sheet.pack(fill=tk.BOTH, expand=True)

            display = self.chart_data.reset_index(drop=True).astype(str).replace('nan', '')
            sheet.headers(list(display.columns))
            sheet.set_sheet_data(display.values.tolist())
            sheet.set_all_column_widths(120)

        except Exception as e:
            from tkinter import messagebox
            messagebox.showerror("Error", f"View data failed: {str(e)}")

    def apply_range(self):
        """应用用户输入的轴范围"""
        try:
            # 获取输入值
            x_min = float(self.x_min_entry.get())
            x_max = float(self.x_max_entry.get())
            y_min = float(self.y_min_entry.get())
            y_max = float(self.y_max_entry.get())

            # 验证输入
            if x_min >= x_max:
                messagebox.showerror(
                    language_manager.get_text('input_error', '输入错误'),
                    language_manager.get_text('x_min_max_error', 'X轴最小值必须小于最大值')
                )
                return

            if y_min >= y_max:
                messagebox.showerror(
                    language_manager.get_text('input_error', '输入错误'),
                    language_manager.get_text('y_min_max_error', 'Y轴最小值必须小于最大值')
                )
                return

            # 应用到图表
            self.ax.set_xlim(x_min, x_max)
            self.ax.set_ylim(y_min, y_max)
            self.canvas.draw()

            # 更新当前范围
            self.current_xlim = [x_min, x_max]
            self.current_ylim = [y_min, y_max]

            # 显示成功消息
            messagebox.showinfo(
                language_manager.get_text('success', '成功'),
                language_manager.get_text('axis_range_applied', '轴范围已应用')
            )

        except ValueError:
            messagebox.showerror(
                language_manager.get_text('input_error', '输入错误'),
                language_manager.get_text('invalid_number', '请输入有效的数字')
            )
        except Exception as e:
            messagebox.showerror(
                language_manager.get_text('error', '错误'),
                language_manager.get_text('apply_failed', f'应用失败: {str(e)}')
            )

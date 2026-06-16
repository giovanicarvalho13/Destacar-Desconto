import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import threading
import os

# ── dependências ──────────────────────────────────────────────────────────────
try:
    import pdfplumber
    from pypdf import PdfReader, PdfWriter
    from reportlab.pdfgen import canvas
    from reportlab.lib.colors import Color
    import io
except ImportError:
    import subprocess, sys
    subprocess.check_call([sys.executable, "-m", "pip", "install",
                           "pdfplumber", "pypdf", "reportlab", "--break-system-packages", "-q"])
    import pdfplumber
    from pypdf import PdfReader, PdfWriter
    from reportlab.pdfgen import canvas
    from reportlab.lib.colors import Color
    import io


# ── lógica de destaque ────────────────────────────────────────────────────────

def get_highlight_rows(pdf_path, threshold):
    page_rows = {}
    with pdfplumber.open(pdf_path) as pdf:
        for page_num, page in enumerate(pdf.pages):
            words = page.extract_words()
            page_height = page.height
            page_width  = page.width

            rows = {}
            for w in words:
                key = round(w['top'], 1)
                rows.setdefault(key, []).append(w)

            highlight_rows = []
            for top in sorted(rows.keys()):
                row_words = sorted(rows[top], key=lambda x: x['x0'])

                #_________ignorar linha de totais____________________
                row_text = ' '. join(w['text'] for w in row_words)
                if "TOTAL" in row_text.upper():
                    continue
                last = row_words[-1]['text']
                val_str = last.replace(',', '.').replace('%', '')
                try:
                    val = float(val_str)
                    if val <= threshold:
                        row_top    = min(w['top']    for w in row_words)
                        row_bottom = max(w['bottom'] for w in row_words)
                        padding = 1.5
                        highlight_rows.append({
                            'top':         row_top - padding,
                            'bottom':      row_bottom + padding,
                            'page_height': page_height,
                            'page_width':  page_width,
                        })
                except (ValueError, TypeError):
                    pass

            page_rows[page_num] = highlight_rows
    return page_rows


def create_overlay(page_width, page_height, highlight_rows, color_rgb, opacity):
    packet = io.BytesIO()
    c = canvas.Canvas(packet, pagesize=(page_width, page_height))
    r, g, b = color_rgb
    fill_color   = Color(r, g, b, alpha=opacity)
    stroke_color = Color(r * 0.7, g * 0.7, b * 0.7, alpha=min(opacity + 0.3, 1.0))
    c.setFillColor(fill_color)
    c.setStrokeColor(stroke_color)
    c.setLineWidth(0.5)
    for row in highlight_rows:
        rl_y       = page_height - row['bottom']
        rect_h     = row['bottom'] - row['top']
        c.rect(18, rl_y, page_width -18 -20, rect_h, fill=1, stroke=1)
    c.save()
    packet.seek(0)
    return packet


def highlight_pdf(input_path, output_path, threshold, color_rgb, opacity, progress_cb):
    page_rows = get_highlight_rows(input_path, threshold)
    reader    = PdfReader(input_path)
    writer    = PdfWriter()
    total_pages = len(reader.pages)

    for page_num, page in enumerate(reader.pages):
        rows = page_rows.get(page_num, [])
        if rows:
            pw = float(page.mediabox.width)
            ph = float(page.mediabox.height)
            overlay_packet = create_overlay(pw, ph, rows, color_rgb, opacity)
            overlay_page   = PdfReader(overlay_packet).pages[0]
            page.merge_page(overlay_page)
        writer.add_page(page)
        progress_cb(int((page_num + 1) / total_pages * 100))

    with open(output_path, "wb") as f:
        writer.write(f)

    total_highlighted = sum(len(v) for v in page_rows.values())
    return total_highlighted


# ── interface ─────────────────────────────────────────────────────────────────

class App(tk.Tk):
    COLOR_OPTIONS = {
        "Vermelho":   (1.0, 0.0, 0.0),
        "Laranja":    (1.0, 0.55, 0.0),
        "Amarelo":    (1.0, 0.9, 0.0),
        "Verde":      (0.0, 0.75, 0.2),
        "Azul":       (0.0, 0.45, 1.0),
        "Rosa":       (1.0, 0.2, 0.6),
    }

    def __init__(self):
        super().__init__()
        self.title("PDF Destacador — Comparativo de Vendas")
        self.resizable(False, False)
        self.configure(bg="#1e1e2e")
        self._build_ui()
        self._center()

    # ── layout ────────────────────────────────────────────────────────────────
    def _build_ui(self):
        PAD = {"padx": 18, "pady": 8}

        # ── cabeçalho ─────────────────────────────────────────────────────────
        header = tk.Frame(self, bg="#181825", pady=14)
        header.pack(fill="x")
        tk.Label(header, text="📄  PDF Destacador", font=("Segoe UI", 16, "bold"),
                 bg="#181825", fg="#cdd6f4").pack()
        tk.Label(header, text="Destaque linhas pelo valor de %DIF",
                 font=("Segoe UI", 9), bg="#181825", fg="#6c7086").pack()

        body = tk.Frame(self, bg="#1e1e2e", padx=24, pady=18)
        body.pack(fill="both", expand=True)

        # ── arquivo de entrada ────────────────────────────────────────────────
        self._section(body, "1. Arquivo PDF de entrada")
        row_in = tk.Frame(body, bg="#1e1e2e")
        row_in.pack(fill="x", pady=(0, 12))

        self.input_var = tk.StringVar()
        entry_in = tk.Entry(row_in, textvariable=self.input_var,
                            font=("Segoe UI", 9), bg="#313244", fg="#cdd6f4",
                            insertbackground="#cdd6f4", relief="flat",
                            highlightthickness=1, highlightbackground="#45475a",
                            highlightcolor="#89b4fa")
        entry_in.pack(side="left", fill="x", expand=True, ipady=6, padx=(0, 8))
        self._btn(row_in, "Procurar…", self._browse_input, accent=False).pack(side="left")

        # ── arquivo de saída ──────────────────────────────────────────────────
        self._section(body, "2. Arquivo PDF de saída")
        row_out = tk.Frame(body, bg="#1e1e2e")
        row_out.pack(fill="x", pady=(0, 12))

        self.output_var = tk.StringVar()
        entry_out = tk.Entry(row_out, textvariable=self.output_var,
                             font=("Segoe UI", 9), bg="#313244", fg="#cdd6f4",
                             insertbackground="#cdd6f4", relief="flat",
                             highlightthickness=1, highlightbackground="#45475a",
                             highlightcolor="#89b4fa")
        entry_out.pack(side="left", fill="x", expand=True, ipady=6, padx=(0, 8))
        self._btn(row_out, "Salvar como…", self._browse_output, accent=False).pack(side="left")

        # ── configurações ─────────────────────────────────────────────────────
        self._section(body, "3. Configurações de destaque")
        cfg = tk.Frame(body, bg="#1e1e2e")
        cfg.pack(fill="x", pady=(0, 12))

        # %DIF threshold
        left = tk.Frame(cfg, bg="#1e1e2e")
        left.pack(side="left", fill="x", expand=True, padx=(0, 16))

        tk.Label(left, text="Valor limite do %DIF  (linhas ≤ este valor serão destacadas)",
                 font=("Segoe UI", 8), bg="#1e1e2e", fg="#a6adc8").pack(anchor="w")

        thresh_row = tk.Frame(left, bg="#1e1e2e")
        thresh_row.pack(fill="x", pady=(4, 0))

        self.threshold_var = tk.DoubleVar(value=-21.0)
        self.threshold_slider = ttk.Scale(thresh_row, from_=-100, to=0,
                                          variable=self.threshold_var,
                                          orient="horizontal",
                                          command=self._on_slider)
        self.threshold_slider.pack(side="left", fill="x", expand=True, padx=(0, 10))

        vcmd = (self.register(self._validate_float), '%P')
        self.threshold_entry = tk.Entry(thresh_row, textvariable=self.threshold_var,
                                        width=8, font=("Segoe UI", 10, "bold"),
                                        bg="#313244", fg="#f38ba8",
                                        insertbackground="#cdd6f4", relief="flat",
                                        highlightthickness=1, highlightbackground="#45475a",
                                        highlightcolor="#89b4fa", justify="center",
                                        validate="key", validatecommand=vcmd)
        self.threshold_entry.pack(side="left")
        self.threshold_entry.bind("<FocusOut>", self._sync_slider)
        self.threshold_entry.bind("<Return>",   self._sync_slider)
        tk.Label(thresh_row, text="%", font=("Segoe UI", 10),
                 bg="#1e1e2e", fg="#a6adc8").pack(side="left", padx=(2, 0))

        # cor
        right = tk.Frame(cfg, bg="#1e1e2e")
        right.pack(side="left", padx=(0, 0))

        tk.Label(right, text="Cor do destaque",
                 font=("Segoe UI", 8), bg="#1e1e2e", fg="#a6adc8").pack(anchor="w")
        self.color_var = tk.StringVar(value="Vermelho")

        color_row = tk.Frame(right, bg="#1e1e2e")
        color_row.pack(pady=(4, 0))
        for name in self.COLOR_OPTIONS:
            rb = tk.Radiobutton(color_row, text=name, variable=self.color_var,
                                value=name, font=("Segoe UI", 8),
                                bg="#1e1e2e", fg="#cdd6f4", selectcolor="#313244",
                                activebackground="#1e1e2e", activeforeground="#cdd6f4",
                                cursor="hand2")
            rb.pack(side="left", padx=3)

        # opacidade
        op_row = tk.Frame(body, bg="#1e1e2e")
        op_row.pack(fill="x", pady=(0, 16))
        tk.Label(op_row, text="Opacidade:", font=("Segoe UI", 8),
                 bg="#1e1e2e", fg="#a6adc8").pack(side="left")
        self.opacity_var = tk.DoubleVar(value=0.30)
        ttk.Scale(op_row, from_=0.05, to=1.0, variable=self.opacity_var,
                  orient="horizontal").pack(side="left", fill="x", expand=True, padx=8)
        self.opacity_label = tk.Label(op_row, text="30 %", width=5,
                                      font=("Segoe UI", 8, "bold"),
                                      bg="#1e1e2e", fg="#a6adc8")
        self.opacity_label.pack(side="left")
        self.opacity_var.trace_add("write", self._update_opacity_label)

        # ── barra de progresso ────────────────────────────────────────────────
        self.progress_var = tk.IntVar(value=0)
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure("TProgressbar", troughcolor="#313244",
                         background="#89b4fa", thickness=8)
        self.progressbar = ttk.Progressbar(body, variable=self.progress_var,
                                           maximum=100, style="TProgressbar")
        self.progressbar.pack(fill="x", pady=(0, 4))

        self.status_var = tk.StringVar(value="Aguardando…")
        tk.Label(body, textvariable=self.status_var, font=("Segoe UI", 8),
                 bg="#1e1e2e", fg="#6c7086").pack(anchor="w")

        # ── botão principal ───────────────────────────────────────────────────
        self._btn(body, "✨  Gerar PDF Destacado",
                  self._run, accent=True).pack(pady=(14, 0), ipadx=24, ipady=6)

    # ── helpers de widget ─────────────────────────────────────────────────────
    def _section(self, parent, text):
        tk.Label(parent, text=text, font=("Segoe UI", 9, "bold"),
                 bg="#1e1e2e", fg="#89b4fa").pack(anchor="w", pady=(6, 2))

    def _btn(self, parent, text, cmd, accent=True):
        bg  = "#89b4fa" if accent else "#45475a"
        fg  = "#1e1e2e" if accent else "#cdd6f4"
        abg = "#74c7ec" if accent else "#585b70"
        return tk.Button(parent, text=text, command=cmd,
                         font=("Segoe UI", 9, "bold" if accent else "normal"),
                         bg=bg, fg=fg, activebackground=abg, activeforeground=fg,
                         relief="flat", cursor="hand2", bd=0)

    # ── callbacks ─────────────────────────────────────────────────────────────
    def _browse_input(self):
        path = filedialog.askopenfilename(
            title="Selecionar PDF de entrada",
            filetypes=[("Arquivos PDF", "*.pdf"), ("Todos os arquivos", "*.*")])
        if path:
            self.input_var.set(path)
            # sugerir nome de saída automaticamente
            if not self.output_var.get():
                base, ext = os.path.splitext(path)
                self.output_var.set(f"{base}_destacado{ext}")

    def _browse_output(self):
        path = filedialog.asksaveasfilename(
            title="Salvar PDF de saída",
            defaultextension=".pdf",
            filetypes=[("Arquivos PDF", "*.pdf")])
        if path:
            self.output_var.set(path)

    def _on_slider(self, _=None):
        v = round(self.threshold_var.get(), 1)
        self.threshold_var.set(v)

    def _sync_slider(self, _=None):
        try:
            v = float(self.threshold_entry.get().replace(',', '.'))
            v = max(-100, min(0, v))
            self.threshold_var.set(v)
        except ValueError:
            pass

    def _validate_float(self, value):
        if value in ("", "-", ""):
            return True
        try:
            float(value.replace(',', '.'))
            return True
        except ValueError:
            return False

    def _update_opacity_label(self, *_):
        pct = int(round(self.opacity_var.get() * 100))
        self.opacity_label.config(text=f"{pct} %")

    def _set_status(self, msg, color="#a6adc8"):
        self.status_var.set(msg)
        # update color via configure on the label is tricky; just update text

    def _run(self):
        inp  = self.input_var.get().strip()
        out  = self.output_var.get().strip()

        if not inp:
            messagebox.showerror("Erro", "Selecione o arquivo PDF de entrada.")
            return
        if not os.path.isfile(inp):
            messagebox.showerror("Erro", "Arquivo de entrada não encontrado.")
            return
        if not out:
            messagebox.showerror("Erro", "Defina o caminho do arquivo de saída.")
            return

        try:
            threshold = float(str(self.threshold_var.get()).replace(',', '.'))
        except ValueError:
            messagebox.showerror("Erro", "Valor de %DIF inválido.")
            return

        color_rgb = self.COLOR_OPTIONS[self.color_var.get()]
        opacity   = round(self.opacity_var.get(), 2)

        self.progress_var.set(0)
        self.status_var.set("Processando…")

        def worker():
            try:
                def progress_cb(pct):
                    self.progress_var.set(pct)

                n = highlight_pdf(inp, out, threshold, color_rgb, opacity, progress_cb)
                self.progress_var.set(100)
                self.status_var.set(
                    f"✅  Concluído! {n} linha(s) destacada(s) | Salvo em: {os.path.basename(out)}")
                messagebox.showinfo(
                    "Concluído",
                    f"{n} linha(s) com %DIF ≤ {threshold}% foram destacadas.\n\nArquivo salvo em:\n{out}")
            except Exception as e:
                self.progress_var.set(0)
                self.status_var.set(f"❌  Erro: {e}")
                messagebox.showerror("Erro ao processar", str(e))

        threading.Thread(target=worker, daemon=True).start()

    def _center(self):
        self.update_idletasks()
        w, h = self.winfo_width(), self.winfo_height()
        sw   = self.winfo_screenwidth()
        sh   = self.winfo_screenheight()
        self.geometry(f"+{(sw - w) // 2}+{(sh - h) // 2}")


if __name__ == "__main__":
    app = App()
    app.mainloop()

"""桌面悬浮价格窗口 - 始终置顶、半透明、可拖拽"""

import tkinter as tk
from pathlib import Path

import yaml

from fetcher import fetch_batch_quotes

BG_COLOR = "#1e1e1e"
FG_COLOR = "#ffffff"
UP_COLOR = "#ff4444"
DOWN_COLOR = "#00cc66"
FLAT_COLOR = "#aaaaaa"
FONT = ("Monaco", 11)


def load_config() -> dict:
    config_path = Path(__file__).parent / "config.yaml"
    with open(config_path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


class OverlayWindow:
    def __init__(self):
        self.config = load_config()
        self.stocks = self.config.get("stocks", [])
        self.poll_interval = self.config.get("poll_interval", 5) * 1000

        self.root = tk.Tk()
        self.root.title("Stock")
        self.root.overrideredirect(True)
        self.root.attributes("-topmost", True)
        self.root.attributes("-alpha", 0.85)
        self.root.configure(bg=BG_COLOR)

        self.labels: list[tk.Label] = []
        for stock in self.stocks:
            label = tk.Label(
                self.root,
                text="  --  ",
                font=FONT,
                bg=BG_COLOR,
                fg=FG_COLOR,
                anchor="w",
                padx=6,
                pady=1,
            )
            label.pack(fill="x")
            self.labels.append(label)

        # 拖拽支持
        self._drag_x = 0
        self._drag_y = 0
        self.root.bind("<Button-1>", self._on_press)
        self.root.bind("<B1-Motion>", self._on_drag)

        # 右键关闭
        self.root.bind("<Button-2>", lambda e: self.root.destroy())
        self.root.bind("<Button-3>", lambda e: self.root.destroy())

        self._update()
        self.root.mainloop()

    def _on_press(self, event):
        self._drag_x = event.x
        self._drag_y = event.y

    def _on_drag(self, event):
        x = self.root.winfo_x() + event.x - self._drag_x
        y = self.root.winfo_y() + event.y - self._drag_y
        self.root.geometry(f"+{x}+{y}")

    def _update(self):
        codes = [s["code"] for s in self.stocks]
        quotes = fetch_batch_quotes(codes)

        for i, stock in enumerate(self.stocks):
            code = stock["code"]
            quote = quotes.get(code)
            if quote is None:
                self.labels[i].config(text="  --  ")
                continue

            current = quote["current"]
            prev_close = quote["prev_close"]
            chg_pct = (current - prev_close) / prev_close * 100

            if chg_pct > 0:
                color = UP_COLOR
            elif chg_pct < 0:
                color = DOWN_COLOR
            else:
                color = FLAT_COLOR

            text = f"  {current:.2f}  "
            self.labels[i].config(text=text, fg=color)

        self.root.after(self.poll_interval, self._update)


if __name__ == "__main__":
    OverlayWindow()

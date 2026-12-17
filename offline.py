import json
import os
import re
import sys
from pathlib import Path
from collections import Counter

VIDEO = set(".mov .mp4 .mkv .avi .ts .m2ts .wmv .webm .rmvb .m4v .flv .mpg .mpeg .iso".split())
SUB = set(".srt .ass .ssa .vtt .sup .sub".split())
RULES = [
    ("待核对", "待查|待确认|重复|未完成"),
    ("电视剧", "电视剧|美剧|日韩剧|欧美剧|[Ss]\\d{1,2}[Ee]\\d+"),
    ("纪录片", "纪录片|紀錄片"),
    ("当代艺术影像", "实验影像|实验电影|艺术家影像|艺术短片"),
    ("导演专题", "导演专题|导演专辑"),
    ("片单合集", "片单合集"),
    ("独立电影", "独立电影"),
    ("艺术电影", "艺术电影|艺术片|欧洲作者电影|亚洲作者电影|经典作者电影"),
    ("动画电影", "动画电影|动画片"),
    ("商业电影", "商业电影|主流电影"),
]


def local_root(value):
    if not value or os.name != "nt":
        raise ValueError()
    import ctypes
    path = Path(value)
    if not re.fullmatch("[a-zA-Z]:", path.drive) or not path.is_absolute():
        raise ValueError()
    if ctypes.windll.kernel32.GetDriveTypeW(path.anchor) != 3:
        raise ValueError()
    if ":" in str(value)[2:] or any(part.endswith((" ", ".")) for part in path.parts[1:]):
        raise ValueError()
    if not path.name or ".." in path.parts:
        raise ValueError()
    for parent in [*reversed(path.parents), path]:
        if parent.lstat().st_file_attributes & 0x1400:
            raise ValueError()
    if not path.is_dir():
        raise ValueError()
    return path


def category(name):
    return next((label for label, pattern in RULES if re.search(pattern, name)), "待核对")


def scan(value):
    root = local_root(value)
    result, skipped = [], []
    for base, dirs, files in os.walk(root, onerror=skipped.append):
        folder = Path(base)
        dirs[:] = [d for d in dirs if safe(folder / d, skipped)]
        names = [f for f in files if Path(f).suffix.lower() in VIDEO | SUB and safe(folder / f, skipped)]
        subs = [Path(f).stem.casefold() for f in names if Path(f).suffix.lower() in SUB]
        for name in names:
            if Path(name).suffix.lower() not in VIDEO:
                continue
            rel = (folder / name).relative_to(root).as_posix()
            stem = Path(name).stem.casefold()
            count = sum(s == stem or s.startswith(stem + ".") for s in subs)
            result.append((category(root.name + "/" + rel), rel, count))
    return sorted(result), len(skipped)


def safe(path, skipped):
    try:
        if not path.lstat().st_file_attributes & 0x1406:
            return True
    except OSError:
        pass
    skipped.append(1)
    return False


def reply(req):
    method = req.get("method")
    if method == "initialize":
        return dict(protocolVersion="2025-03-26", capabilities={"tools": {}},
                    serverInfo={"name": "lone-offline", "version": "1.0"})
    if method == "ping":
        return {}
    if method == "tools/list":
        return {"tools": [dict(name="media_counts", description="仅返回离线影视分类数量，不含片名",
                               inputSchema={"type": "object", "properties": {}, "additionalProperties": False})]}
    if method != "tools/call":
        raise KeyError()
    params = req["params"]
    if params.get("name") != "media_counts" or params.get("arguments", {}) != {}:
        raise ValueError()
    try:
        rows, skipped = scan(os.environ.get("LONE_MEDIA_ROOT"))
        msg = dict(counts=Counter(r[0] for r in rows), skipped=skipped)
        return {"content": [{"type": "text", "text": json.dumps(msg, ensure_ascii=False)}]}
    except (ValueError, OSError):
        return {"isError": True, "content": [{"type": "text", "text": "未设置可用的本地影视目录"}]}


def serve():
    for line in sys.stdin.buffer:
        out = {"jsonrpc": "2.0", "id": None}
        try:
            req = json.loads(line)
            if "id" not in req:
                continue
            out["id"] = req["id"]
            out["result"] = reply(req)
        except Exception:
            out["error"] = {"code": -32602, "message": "Invalid or unavailable request"}
        sys.stdout.buffer.write(json.dumps(out).encode() + b"\n")
        sys.stdout.buffer.flush()


def desktop():
    import tkinter as tk
    from tkinter import ttk
    app = tk.Tk()
    app.title("LONE   /   离线影视盘点")
    app.geometry("980x610")
    status = tk.StringVar(value="选择本地影视文件夹。仅按名称推测分类，不修改原文件。")
    def choose():
        value = entry.get().strip().strip(chr(34))
        if not value:
            return
        table.delete(*table.get_children())
        try:
            rows, skipped = scan(value)
        except (ValueError, OSError):
            status.set("请选择本机固定磁盘上的普通子目录。网络盘、链接目录和盘符根目录已禁用。")
            return
        for row in rows:
            table.insert("", "end", values=row)
        status.set(f"视频 {len(rows)}   ·   跳过 {skipped}   ·   " + "   ".join(f"{k} {v}" for k,v in Counter(r[0] for r in rows).items()))
    ttk.Label(app, text="本地影视目录路径").pack(anchor="w", padx=20, pady=6)
    entry = ttk.Entry(app, exportselection=False)
    entry.pack(fill="x", padx=20)
    ttk.Button(app, text="开始只读盘点", command=choose).pack(anchor="w", padx=20, pady=16)
    ttk.Label(app, textvariable=status, wraplength=900).pack(anchor="w", padx=20, pady=6)
    table = ttk.Treeview(app, columns=("kind","file","sub"), show="headings")
    for col, title, width in zip(table["columns"], ("建议分类","相对路径","同名外挂字幕数"), (130,660,130)):
        table.heading(col, text=title)
        table.column(col, width=width)
    bar = ttk.Scrollbar(app, command=table.yview)
    table.configure(yscrollcommand=bar.set)
    bar.pack(side="right", fill="y")
    table.pack(fill="both", expand=True, padx=16, pady=12)
    app.mainloop()


if __name__ == "__main__":
    serve() if "--mcp" in sys.argv else desktop()



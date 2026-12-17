"""Local stdio. Never expose URL, selectors, shell, or credentials to tool arguments."""
import json
import os
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from lan_browser import browser, sync_playwright, origin

READ = {
    "nas_list": ("列出娱乐下指定目录的直接子项", ["folder"]),
    "video_classes": ("列出极影视分类", []),
}
WRITE = {
    "nas_mkdir": ("在娱乐目录下新建文件夹", ["folder", "name"]),
    "nas_move": ("移动一个同名不覆盖的项目到已有目录", ["source", "target"]),
    "video_create": ("创建极影视自建分类，绑定娱乐下的一个目录", ["name", "folder"]),
    "video_rename": ("重命名极影视自建分类", ["old", "name"]),
}


def tools():
    if os.getenv("LONE_WRITE") != "1":
        return READ
    # 极影视可能向云端提交文件信息，单独隔离分类创建。
    if os.getenv("LONE_ALLOW_CLOUD_MATCH") != "1":
        return {k: v for k, v in (READ | WRITE).items() if k != "video_create"}
    return READ | WRITE


def definitions():
    for name, (desc, keys) in tools().items():
        props = {k: {"type": "string", "minLength": 1} for k in keys}
        yield dict(name=name, description=desc + "。路径以娱乐为根，用 / 分隔，根目录填 /。",
                   inputSchema=dict(type="object", properties=props, required=keys, additionalProperties=False))


def validate(name, args):
    if name not in tools() or not isinstance(args, dict) or set(args) != set(tools()[name][1]):
        raise ValueError()
    for key, value in args.items():
        if not isinstance(value, str) or len(value) > 512:
            raise ValueError()
        if key in ("folder", "target") and value == "/":
            continue
        parts = value.split("/")
        if key in ("name", "old") and len(parts) != 1:
            raise ValueError()
        if any(not x or x.startswith(".") or x != x.strip() or x.endswith(".") for x in parts):
            raise ValueError()
        if any(c in "\\:%" or not c.isprintable() for c in value):
            raise ValueError()
    if name == "nas_move":
        src, dest = args["source"].casefold(), args["target"].casefold()
        if dest == src or dest.startswith(src + "/") or dest == (src.rpartition("/")[0] or "/"):
            raise ValueError()


def dispatch(req, execute):
    method = req["method"]
    if method == "initialize":
        return dict(protocolVersion="2025-03-26", capabilities={"tools": {}},
                    serverInfo={"name": "lone-lan", "version": "0.2.0"})
    if method == "ping":
        return {}
    if method == "tools/list":
        return {"tools": list(definitions())}
    if method != "tools/call":
        raise ValueError()
    params = req["params"]
    name, args = params["name"], params.get("arguments", {})
    validate(name, args)
    try:
        result = execute(name, args)
        return {"content": [{"type": "text", "text": json.dumps(result, ensure_ascii=False)}]}
    except Exception:
        return {"isError": True, "content": [{"type": "text", "text": "操作未验证。请检查登录、路径和实际状态，勿盲目重试。"}]}


def serve(execute):
    for line in sys.stdin.buffer:
        out = dict(jsonrpc="2.0", id=None)
        try:
            req = json.loads(line)
            if "id" not in req:
                continue
            out["id"] = req["id"]
            out["result"] = dispatch(req, execute)
        except Exception:
            out["error"] = dict(code=-32602, message="Invalid request or disabled tool")
        sys.stdout.buffer.write(json.dumps(out).encode() + b"\n")
        sys.stdout.buffer.flush()

def exact(scope, text):
    return scope.get_by_text(text, exact=True).and_(scope.locator(":visible"))


def unique(scope, text):
    item = exact(scope, text)
    item.wait_for(state="visible")
    if item.count() != 1:
        raise ValueError()
    return item


def app(page, title, marker):
    page.set_default_timeout(30000)
    unique(page, title).dblclick()
    for _ in range(140):
        frames = [f for f in page.frames if exact(f, marker).count()]
        if len(frames) == 1:
            return frames[0]
        page.wait_for_timeout(250)
    raise ValueError()


def submit(scope, value):
    field = scope.locator('input:visible:not([type="hidden"]):not([type="password"]):focus')
    field.fill(value)
    unique(scope, "确定").click()


def classifications(page):
    scope = app(page, "极影视", "新建分类")
    unique(scope, "设置").click()
    scope.locator(".contentContain .item .name.bold:visible").first.wait_for()
    return scope


def rename_class(scope, old, name):
    if exact(scope, name).count():
        raise ValueError()
    row = unique(scope, old).locator("xpath=ancestor::*[.//*[normalize-space(text())='修改名称']][1]")
    unique(row, "修改名称").click()
    unique(scope, "修改分类名称").wait_for()
    submit(scope, name)
    unique(scope, "修改名称成功").wait_for()
    unique(scope, name).wait_for()
    return {"verified": True}


def create_class(scope, name, folder):
    if exact(scope, name).count():
        raise ValueError()
    unique(scope, "新建分类").click()
    unique(scope, "选择文件夹").wait_for()
    unique(scope, "分类").locator("xpath=..").locator("input:visible").fill(name)
    unique(scope, "选择文件夹").click()
    unique(scope, "选择文件添加到极影视").wait_for()
    if folder == "/":
        raise ValueError()
    parts = ["娱乐"] + folder.split("/")
    for part in parts[:-1]:
        node = unique(scope, part)
        node.locator("xpath=..").locator('[class*="arrow"]:visible').click()
    node = unique(scope, parts[-1])
    node.locator("xpath=..").locator('[class*="checkbox"]:visible').click()
    unique(scope, "选中1").wait_for()
    exact(scope, "确定").last.click()
    unique(scope, "/我的文件/娱乐/" + folder).wait_for()
    unique(scope, "确定").click()
    unique(scope, "添加成功").wait_for()
    return {"accepted": True}

def folder_view(page, folder):
    scope = app(page, "个人空间", "娱乐")
    parts = ["娱乐"] + ([] if folder == "/" else folder.split("/"))
    for part in parts:
        entry = scope.locator(".filename:visible").get_by_text(part, exact=True)
        entry.dblclick()
        scope.locator(".breadcrumbItem.disabled:visible").get_by_text(part, exact=True).or_(
            scope.locator(".breadcrumbItem.disabled:visible").and_(scope.get_by_text(part, exact=True))
        ).first.wait_for()
        page.wait_for_timeout(700)
    return scope, scope.locator("body")


def names(area):
    rows = area.locator(".filename:visible")
    values = rows.all_inner_texts()
    if not values and not area.get_by_text("共0个", exact=True).count():
        raise ValueError()
    return values


def files(page, name, args):
    folder = args.get("folder", args.get("target"))
    scope, area = folder_view(page, folder)
    entries = names(area)
    if name == "nas_list":
        return {"visible": entries}
    item = args["name"] if name == "nas_mkdir" else args["source"].split("/")[-1]
    if item.casefold() in {s.casefold() for s in entries}:
        raise ValueError()
    if name == "nas_mkdir":
        unique(area, "新建").click()
        unique(scope, "文件夹").click()
        field = area.locator("input:focus")
        field.fill(item)
        field.press("Enter")
    else:
        parent = args["source"].rpartition("/")[0] or "/"
        source_page = page.context.new_page()
        source_page.goto(origin() + "/home/", wait_until="domcontentloaded")
        _, src = folder_view(source_page, parent)
        entry = src.locator(".filename:visible").get_by_text(item, exact=True)
        entry.click(button="right")
        unique(src, "移动到").click()
        dialog = source_page.locator('[role="dialog"]:visible')
        for part in ["娱乐"] + ([] if folder == "/" else folder.split("/")):
            unique(dialog, part).dblclick()
        unique(dialog, "我的文件/娱乐/" + (folder + "/" if folder != "/" else "")).wait_for()
        unique(dialog, "确定").click()
        entry.wait_for(state="detached")
        page.reload(wait_until="domcontentloaded")
        _, area = folder_view(page, folder)
    area.locator(".filename:visible").get_by_text(item, exact=True).wait_for()
    return {"verified_destination": True}


def execute(name, args):
    with sync_playwright() as p:
        ctx, page = browser(p)
        try:
            if name in ("nas_list", "nas_mkdir", "nas_move"):
                return files(page, name, args)
            scope = classifications(page)
            if name == "video_rename":
                return rename_class(scope, **args)
            if name == "video_create":
                return create_class(scope, **args)
            scope.locator(".contentContain .item .name.bold:visible").first.wait_for()
            labels = scope.locator('.contentContain .item .name.bold:visible').all_inner_texts()
            if not labels:
                raise ValueError()
            return labels
        finally:
            ctx.close()


if __name__ == "__main__":
    serve(execute)

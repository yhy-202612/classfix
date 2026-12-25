"""Optional console-only distribution of the same Explorer action."""
import sys
from evetech import ppt_console, ppt_menu


def run(args):
    if args[:1] == [ppt_menu.OPTION]:
        return ppt_console.main(args[1:])
    if args:
        return ppt_console.main(args)
    if not sys.stdout.isatty():
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    print("PowerPoint · 右键跟踪设置\n")
    print("请将本程序放在固定目录。只设置当前用户的课件右键菜单，保留默认打开方式。")
    print("跟踪时在本机记录课件路径及可读取的报错。请勿公开含隐私的日志。\n")
    print("1  添加或更新「用 PowerPoint 打开并跟踪」\n2  移除右键跟踪\n回车退出")
    choice = input("> ").strip()
    if choice in ("1", "2"):
        try:
            ppt_menu.configure(choice == "1")
            print("已添加，Windows 11 请在「显示更多选项」里查看。" if choice == "1" else "已移除。")
        except (OSError, ValueError) as exc:
            print("操作未完成", exc)
        input("按回车关闭。")
    return 0


if __name__ == "__main__":
    raise SystemExit(run(sys.argv[1:]))

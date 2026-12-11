"""「积分用途」清单：哪些 AI 诊断会消耗积分，以及从账号页怎么进入。"""

from . import cloud

# 每项都能分页跳转；「直接分析」能否启用由调用方结合当前状态判断。
POINT_USAGE = (
    {
        "kind": "check",
        "title": "课前巡检 AI 分析",
        "description": "把巡检结果交给 AI，给出设备复杂故障的处理建议。",
        "route": "check",
        "route_title": "课前巡检",
        "hint": "需要一次课前巡检结果",
    },
    {
        "kind": "audio",
        "title": "声音诊断 AI 分析",
        "description": "分析输出设备、系统音量与 PowerPoint 音量会话。",
        "route": "audio",
        "route_title": "声音诊断",
        "hint": "需要一次声音诊断结果",
    },
    {
        "kind": "video",
        "title": "PPT 视频诊断 AI 分析",
        "description": "结合课件视频引用与编码给出修复建议。",
        "route": "video",
        "route_title": "PPT 视频诊断",
        "hint": "需要先指定 PPT 课件",
    },
)


def cost_text(account, kind):
    return "%d 积分/次" % cloud.cost_of(account, kind)

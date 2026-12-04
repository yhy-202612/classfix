#!/usr/bin/env bash
# 在没有 Windows 的机器（沙箱/CI）上给桌鹅 C# 代码做编译级自检。
#
# 用途：改了 client/desktop_goose/src/*.cs 之后，先在这里过一遍 mcs /langversion:5，
# 再交给 Windows 侧出正式包——省掉「打完包才发现编译不过」的一轮往返。
#
# 局限：mono 没有 Windows 的 UIAutomation，这里用一个最小桩代替（只覆盖 TouchKeyboard.cs
# 用到的成员）。桩只用于类型检查，绝不进入交付包；正式构建仍走 Windows 的 csc + 真 UIAutomationClient.dll。
#
# 用法：bash tools/compile-check-linux.sh
set -u
root=$(cd "$(dirname "$0")/.." && pwd)
src="$root/client/desktop_goose/src"
work=$(mktemp -d)

if ! command -v mcs >/dev/null 2>&1; then
  echo "mcs 不存在。Debian/Ubuntu: apt-get install -y mono-devel" >&2
  exit 2
fi

cat > "$work/AutomationStub.cs" <<'STUB'
using System;
namespace System.Windows.Automation
{
    public class ElementNotAvailableException : Exception { }
    public class ControlType
    {
        public static readonly ControlType Edit = new ControlType();
        public static readonly ControlType Document = new ControlType();
        public static readonly ControlType ComboBox = new ControlType();
    }
    public class AutomationPattern { public static readonly AutomationPattern Dummy = new AutomationPattern(); }
    public class AutomationTextAttribute { public static readonly AutomationTextAttribute Dummy = new AutomationTextAttribute(); }
    public class ValuePattern
    {
        public static AutomationPattern Pattern { get { return AutomationPattern.Dummy; } }
        public ValuePatternInformation Current { get { return new ValuePatternInformation(); } }
        public struct ValuePatternInformation { public bool IsReadOnly; public string Value; }
    }
    public class TextPattern
    {
        public static AutomationPattern Pattern { get { return AutomationPattern.Dummy; } }
        public static AutomationTextAttribute IsReadOnlyAttribute { get { return AutomationTextAttribute.Dummy; } }
        public TextPatternRange DocumentRange { get { return new TextPatternRange(); } }
    }
    public class TextPatternRange { public object GetAttributeValue(AutomationTextAttribute a) { return null; } }
    public class AutomationElement
    {
        public struct AutomationElementInformation
        {
            public int ProcessId;
            public bool IsEnabled;
            public bool HasKeyboardFocus;
            public bool IsKeyboardFocusable;
            public bool IsKeyboardFocusable;
            public ControlType ControlType;
            public string Name;
        }
        public static AutomationElement FocusedElement { get { return null; } }
        public AutomationElementInformation Current { get { return new AutomationElementInformation(); } }
        public int[] GetRuntimeId() { return new int[0]; }
        public bool TryGetCurrentPattern(AutomationPattern p, out object value) { value = null; return false; }
    }
}
STUB

mcs -target:library -out:"$work/UIAutomationClient.dll" "$work/AutomationStub.cs" || { echo "桩编译失败" >&2; exit 1; }

# 只编可离线校验的两个文件：键盘控制与 Win32 封装（其余文件依赖 Windows GoosModdingAPI / WPF）
out="$work/check.dll"
if mcs -langversion:5 -target:library -nowarn:0618 \
      -r:System.Drawing.dll -r:System.Windows.Forms.dll -r:"$work/UIAutomationClient.dll" \
      -out:"$out" "$src/Native.cs" "$src/TouchKeyboard.cs"; then
  echo "COMPILE OK  $(basename "$out") $(stat -c%s "$out" 2>/dev/null || echo '?') B"
  rm -rf "$work"
  exit 0
fi
echo "COMPILE FAILED" >&2
exit 1

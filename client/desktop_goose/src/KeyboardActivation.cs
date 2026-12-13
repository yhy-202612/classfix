using System;

namespace ClassroomGoose
{
    // A focus episode may ask Windows to show its pane. Losing focus only cancels
    // pending work. No state here can request a hide, even on shutdown.
    internal sealed class KeyboardActivation
    {
        internal enum Step { None, Show, InvokeIfHidden, RetryShow }

        private IntPtr foreground, window;
        private int[] element;
        private long started;
        private int stage;

        internal bool Pending { get { return stage != 0; } }

        internal void Reset()
        {
            foreground = window = IntPtr.Zero;
            element = null;
            stage = 0;
        }

        internal void Observe(IntPtr owner, IntPtr editor, int[] runtimeId, long now)
        {
            if (owner == IntPtr.Zero) { Reset(); return; }
            if (foreground != owner || window != editor ||
                (runtimeId != null && element != null && !SameElement(runtimeId, element)))
            {
                started = now;
                stage = 1;
                element = null;
            }
            foreground = owner;
            window = editor;
            if (runtimeId != null) element = runtimeId;
        }

        internal Step Next(bool visible, long now)
        {
            // A user who dismisses a visible keyboard must be able to keep it closed.
            if (visible) stage = 0;
            if (stage == 1) { stage = 2; return Step.Show; }
            if (stage == 2 && now - started >= 300) { stage = 3; return Step.InvokeIfHidden; }
            if (stage == 3 && now - started >= 1000) { stage = 0; return Step.RetryShow; }
            return Step.None;
        }

        private static bool SameElement(int[] first, int[] second)
        {
            if (first.Length != second.Length) return false;
            for (int i = 0; i < first.Length; ++i)
                if (first[i] != second[i]) return false;
            return true;
        }
    }
}

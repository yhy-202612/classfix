$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing

Add-Type -ReferencedAssemblies @('System.Windows.Forms', 'System.Drawing') -TypeDefinition @'
using System;
using System.Drawing;
using System.Runtime.InteropServices;
using System.Windows.Forms;

public class CaretControl : Control {
    [DllImport("user32.dll")] static extern bool CreateCaret(IntPtr window, IntPtr bitmap, int width, int height);
    [DllImport("user32.dll")] static extern bool SetCaretPos(int x, int y);
    [DllImport("user32.dll")] static extern bool ShowCaret(IntPtr window);
    [DllImport("user32.dll")] static extern bool DestroyCaret();

    public CaretControl() {
        SetStyle(ControlStyles.Selectable, true);
        TabStop = true;
        BackColor = Color.White;
        AccessibleName = "Custom caret";
    }

    protected override void OnMouseDown(MouseEventArgs e) {
        base.OnMouseDown(e);
        Focus();
    }
    protected override void OnGotFocus(EventArgs e) {
        base.OnGotFocus(e);
        CreateCaret(Handle, IntPtr.Zero, 2, 18);
        SetCaretPos(4, 8);
        ShowCaret(Handle);
    }
    protected override void OnLostFocus(EventArgs e) {
        DestroyCaret();
        base.OnLostFocus(e);
    }
}
'@

$form = [Windows.Forms.Form]::new()
$form.Text = 'EveTech Windows keyboard check'
$form.StartPosition = 'Manual'
$form.Location = [Drawing.Point]::new(30, 25)
$form.ClientSize = [Drawing.Size]::new(440, 328)
$form.Font = [Drawing.Font]::new('Segoe UI', 10)

function Add-Editor($editor, [string]$name, [int]$y, [int]$height) {
    $label = [Windows.Forms.Label]::new()
    $label.Text = $name
    $label.SetBounds(16, $y, 400, 21)
    $form.Controls.Add($label)
    $editor.AccessibleName = $name
    $editor.SetBounds(16, ($y + 23), 400, $height)
    $form.Controls.Add($editor)
}

$plain = [Windows.Forms.TextBox]::new()
Add-Editor $plain 'Single line' 15 24
$rich = [Windows.Forms.RichTextBox]::new()
Add-Editor $rich 'Rich text' 81 83
$readOnly = [Windows.Forms.TextBox]::new()
$readOnly.ReadOnly = $true
$readOnly.Text = 'Selectable text for reading'
Add-Editor $readOnly 'Read only' 208 24

$blur = [Windows.Forms.Button]::new()
$blur.Text = 'Leave editor'
$blur.SetBounds(16, 279, 130, 34)
$form.Controls.Add($blur)
$custom = [CaretControl]::new()
$custom.SetBounds(181, 280, 235, 32)
$form.Controls.Add($custom)
$form.ActiveControl = $blur
[void]$form.ShowDialog()

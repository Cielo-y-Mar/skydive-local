# Check only the visible document of the foreground app. Never read page text.
param([ValidateSet("bilibili","notepad","calculator","browser")]$Target)
$ErrorActionPreference = "Stop"
Add-Type -AssemblyName UIAutomationClient,UIAutomationTypes
Add-Type -TypeDefinition 'using System; using System.Runtime.InteropServices; public class ForegroundWindow { [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow(); }'
$ae=[System.Windows.Automation.AutomationElement]
$root=$ae::FromHandle([ForegroundWindow]::GetForegroundWindow())
$proc=Get-Process -Id $root.Current.ProcessId
if ($Target -eq 'notepad' -and $proc.ProcessName -eq 'notepad'){exit 0}
if ($Target -eq 'calculator' -and ($proc.ProcessName -match '^Calculator(App)?$' -or ($proc.ProcessName -eq 'ApplicationFrameHost' -and $root.Current.Name -match 'Calculator|计算器'))){exit 0}
if ($proc.ProcessName -notin @('chrome','msedge','firefox','brave','vivaldi','opera')){exit 2}
if ($Target -eq 'browser'){exit 0}
if ($Target -ne 'bilibili' -or $root.Current.Name -notmatch '哔哩哔哩|bilibili'){exit 3}
$condition=New-Object System.Windows.Automation.PropertyCondition($ae::ControlTypeProperty,[System.Windows.Automation.ControlType]::Document)
$doc=$root.FindFirst([System.Windows.Automation.TreeScope]::Descendants,$condition)
if (!$doc -or $doc.Current.IsOffscreen){exit 4}
$value=$doc.GetCurrentPattern([System.Windows.Automation.ValuePattern]::Pattern).Current.Value
if ($value -notmatch '^https://(www\.)?bilibili\.com/?([?#].*)?$'){exit 5}
$link=New-Object System.Windows.Automation.PropertyCondition($ae::ControlTypeProperty,[System.Windows.Automation.ControlType]::Hyperlink)
if (!$doc.FindFirst([System.Windows.Automation.TreeScope]::Descendants,$link)){exit 6}
exit 0


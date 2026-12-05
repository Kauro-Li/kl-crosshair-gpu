// KL 外置准星（GPU 版）—— 启动器
//
// 编译（无需下载任何工具，使用 Windows 自带的 C# 编译器）：
//   csc /target:winexe /platform:anycpu /optimize+ /out:KL准星.exe ^
//       /win32icon:assets\app.ico /reference:System.Windows.Forms.dll tools\launcher.cs
//
// 行为：
//   1. 以 exe 所在目录为工作目录（配置、assets 都在那里）
//   2. 优先用 .venv\Scripts\pythonw.exe 启动（无控制台窗口）
//   3. .venv 缺失或依赖不完整时，自动调用 install_windows.cmd 修复后再启动
//   4. 没有 .venv 但系统 Python 已装好依赖时，回落到系统 pythonw
using System;
using System.Diagnostics;
using System.IO;
using System.Reflection;
using System.Text;
using System.Windows.Forms;

internal static class Launcher
{
    private const string Module = "crosshair_gpu";
    private const string Title = "KL 外置准星";

    [STAThread]
    private static int Main(string[] args)
    {
        try
        {
            return Run(args);
        }
        catch (Exception ex)
        {
            return Fail("启动器内部错误：" + ex.Message + "\n\n" + ex.StackTrace);
        }
    }

    private static int Run(string[] args)
    {
        string dir = Path.GetDirectoryName(Assembly.GetExecutingAssembly().Location);
        if (string.IsNullOrEmpty(dir) || !Directory.Exists(dir))
        {
            return Fail("无法确定程序所在目录。");
        }

        string venvPy = Path.Combine(dir, @".venv\Scripts\pythonw.exe");
        string venvPyConsole = Path.Combine(dir, @".venv\Scripts\python.exe");
        string installer = Path.Combine(dir, "install_windows.cmd");

        // 1) 环境不完整 -> 先跑安装脚本（会显示进度窗口）
        if (!File.Exists(venvPy) || !CanImport(venvPyConsole))
        {
            if (!File.Exists(installer))
            {
                return Fail("缺少运行环境，且找不到 install_windows.cmd。\n\n"
                            + "请把本程序放在完整目录里运行。");
            }
            if (!RunInstaller(installer, dir))
            {
                return Fail("运行 install_windows.cmd 失败。\n\n"
                            + "请手动运行该脚本，或查看同目录的 install.log。");
            }
            if (!File.Exists(venvPy))
            {
                // 安装脚本可能只装了依赖但没建 venv（例如用了系统 Python）
                if (!CanImport(venvPyConsole))
                {
                    return Fail("安装完成后仍然找不到可用的 Python 环境。\n\n"
                                + "请查看 install.log，或手动运行 install_windows.cmd。");
                }
            }
        }

        // 2) 启动
        if (File.Exists(venvPy) && CanImport(venvPyConsole))
        {
            if (Launch(venvPy, dir, args))
            {
                return 0;
            }
            return Fail("启动失败：.venv 里的 Python 无法启动。\n\n"
                        + "请尝试运行 install_windows.cmd 修复。");
        }

        // 3) 回落：系统 Python
        foreach (string candidate in new[] { "pythonw.exe", "python.exe" })
        {
            if (Launch(candidate, dir, args, quiet: true))
            {
                return 0;
            }
        }
        return Fail("找不到可用的 Python 运行环境。\n\n"
                    + "请双击 install_windows.cmd 完成一次安装。");
    }

    private static bool RunInstaller(string installer, string dir)
    {
        try
        {
            var info = new ProcessStartInfo("cmd.exe", "/c \"" + installer + "\"")
            {
                WorkingDirectory = dir,
                UseShellExecute = true,
                WindowStyle = ProcessWindowStyle.Normal,
            };
            using (Process p = Process.Start(info))
            {
                if (p == null)
                {
                    return false;
                }
                p.WaitForExit();
                return true;
            }
        }
        catch (Exception)
        {
            return false;
        }
    }

    /// <summary>Can this interpreter import moderngl + glfw?</summary>
    private static bool CanImport(string pythonExe)
    {
        if (string.IsNullOrEmpty(pythonExe) || !File.Exists(pythonExe))
        {
            return false;
        }
        try
        {
            var info = new ProcessStartInfo(pythonExe, "-c \"import moderngl, glfw\"")
            {
                UseShellExecute = false,
                CreateNoWindow = true,
                RedirectStandardOutput = true,
                RedirectStandardError = true,
                WorkingDirectory = Path.GetDirectoryName(pythonExe),
            };
            using (Process p = Process.Start(info))
            {
                if (p == null)
                {
                    return false;
                }
                p.StandardOutput.ReadToEnd();
                p.StandardError.ReadToEnd();
                return p.WaitForExit(20000) && p.ExitCode == 0;
            }
        }
        catch (Exception)
        {
            return false;
        }
    }

    private static bool Launch(string pythonExe, string dir, string[] args, bool quiet = false)
    {
        var sb = new StringBuilder();
        sb.Append("-X utf8 -m ").Append(Module);
        if (args != null)
        {
            foreach (string a in args)
            {
                sb.Append(' ').Append(Quote(a));
            }
        }
        try
        {
            var info = new ProcessStartInfo(pythonExe, sb.ToString())
            {
                WorkingDirectory = dir,
                UseShellExecute = false,
                CreateNoWindow = true,
            };
            Process p = Process.Start(info);
            return p != null;
        }
        catch (Exception ex)
        {
            if (quiet)
            {
                return false;
            }
            Fail("启动失败：" + ex.Message + "\n\n解释器：" + pythonExe);
            return false;
        }
    }

    private static string Quote(string arg)
    {
        if (arg == null || arg.Length == 0)
        {
            return "\"\"";
        }
        if (arg.IndexOf(' ') < 0 && arg.IndexOf('"') < 0)
        {
            return arg;
        }
        return "\"" + arg.Replace("\"", "\\\"") + "\"";
    }

    private static int Fail(string message)
    {
        try
        {
            MessageBox.Show(message, Title + " - 启动失败",
                            MessageBoxButtons.OK, MessageBoxIcon.Error);
        }
        catch (Exception)
        {
        }
        return 1;
    }
}

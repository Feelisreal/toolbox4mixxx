using System;
using System.Diagnostics;
using System.IO;
using System.Reflection;
using System.Windows.Forms;

[assembly: AssemblyTitle("Toolbox4Mixxx")]
[assembly: AssemblyDescription("Rekordbox export and library insights for Mixxx")]
[assembly: AssemblyProduct("Toolbox4Mixxx")]
[assembly: AssemblyCompany("Toolbox4Mixxx")]
[assembly: AssemblyVersion("0.10.0.0")]
[assembly: AssemblyFileVersion("0.10.0.0")]

namespace MixxxStudioLauncher
{
    internal static class Program
    {
        [STAThread]
        private static int Main()
        {
            string baseDir = AppDomain.CurrentDomain.BaseDirectory;
            string pythonw = Path.Combine(baseDir, "runtime", "pythonw.exe");
            string appDir = Path.Combine(baseDir, "app");
            string logPath = Path.Combine(
                Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData),
                "Toolbox4Mixxx",
                "logs",
                "app.log"
            );

            if (!File.Exists(pythonw) || !Directory.Exists(appDir))
            {
                MessageBox.Show(
                    "Die App-Dateien wurden nicht vollständig gefunden.\n\n" +
                    "Bitte den kompletten Ordner „Toolbox4Mixxx“ entpacken und nicht nur die EXE kopieren.",
                    "Toolbox4Mixxx",
                    MessageBoxButtons.OK,
                    MessageBoxIcon.Error
                );
                return 1;
            }

            try
            {
                ProcessStartInfo startInfo = new ProcessStartInfo();
                startInfo.FileName = pythonw;
                startInfo.Arguments = "-m mixxx_studio";
                startInfo.WorkingDirectory = appDir;
                startInfo.UseShellExecute = false;
                startInfo.CreateNoWindow = true;
                startInfo.WindowStyle = ProcessWindowStyle.Hidden;
                startInfo.EnvironmentVariables["PYTHONUTF8"] = "1";
                startInfo.EnvironmentVariables["PYTHONDONTWRITEBYTECODE"] = "1";
                startInfo.EnvironmentVariables["PYTHONNOUSERSITE"] = "1";
                startInfo.EnvironmentVariables.Remove("PYTHONPATH");
                startInfo.EnvironmentVariables.Remove("PYTHONHOME");

                using (Process process = Process.Start(startInfo))
                {
                    if (process == null)
                    {
                        MessageBox.Show(
                            "Toolbox4Mixxx konnte nicht gestartet werden.",
                            "Toolbox4Mixxx",
                            MessageBoxButtons.OK,
                            MessageBoxIcon.Error
                        );
                        return 1;
                    }

                    process.WaitForExit();
                    int exitCode = process.ExitCode;
                    if (exitCode != 0)
                    {
                        MessageBox.Show(
                            "Toolbox4Mixxx wurde unerwartet beendet (Code " + exitCode + ").\n\n" +
                            "Details stehen im Log:\n" + logPath,
                            "Toolbox4Mixxx",
                            MessageBoxButtons.OK,
                            MessageBoxIcon.Error
                        );
                    }
                    return exitCode;
                }
            }
            catch (Exception exception)
            {
                MessageBox.Show(
                    "Toolbox4Mixxx konnte nicht gestartet werden.\n\n" +
                    exception.Message + "\n\nLog: " + logPath,
                    "Toolbox4Mixxx",
                    MessageBoxButtons.OK,
                    MessageBoxIcon.Error
                );
                return 1;
            }
        }
    }
}

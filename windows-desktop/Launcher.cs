using System;
using System.Diagnostics;
using System.IO;

internal static class Launcher
{
    [STAThread]
    private static void Main(string[] args)
    {
        if (args.Length != 1 || !Path.IsPathRooted(args[0]))
            return;

        string directory = AppDomain.CurrentDomain.BaseDirectory;
        string server = Path.Combine(directory, "server.cjs");
        using (Process.Start(new ProcessStartInfo
        {
            FileName = args[0],
            Arguments = "\"" + server + "\"",
            WorkingDirectory = directory,
            UseShellExecute = false,
            CreateNoWindow = true
        })) { }
    }
}

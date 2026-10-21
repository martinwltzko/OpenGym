using System;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Text;
using System.Threading;

namespace OpenGymDesktop
{
    internal static class TrayChecks
    {
        private static void Check(bool value, string message) { if (!value) throw new Exception(message); }
        private static int Main(string[] args)
        {
            Program.Root=Path.GetFullPath(args[0]);
            string python=Program.FindPython();
            Check(File.Exists(python),"Private Python not found");
            var values=new[]{@"C:\Projekt mit Leerzeichen\ä\", "a\"b\\\"c", "", @"C:\plain"};
            var info=new ProcessStartInfo(python,"-s -c "+Program.Quote("import json,sys;print(json.dumps(sys.argv[1:]))")+" "+String.Join(" ",values.Select(Program.Quote))) {
                CreateNoWindow=true,UseShellExecute=false,RedirectStandardOutput=true,StandardOutputEncoding=Encoding.UTF8 };
            info.EnvironmentVariables["PYTHONUTF8"]="1";
            using(var process=Process.Start(info)) {
                string result=process.StandardOutput.ReadToEnd();
                Check(process.WaitForExit(5000)&&process.ExitCode==0,"Argument probe failed");
                Check(Program.Json.Deserialize<string[]>(result).SequenceEqual(values),"Windows argument quoting changed data");
            }
            string folder=Path.Combine(Program.Root,"data","cache","desktop-tests",Guid.NewGuid().ToString("N"));
            Directory.CreateDirectory(folder);string pidFile=Path.Combine(folder,"child.pid");
            string code="import subprocess,sys,time,pathlib;time.sleep(.5);p=subprocess.Popen([sys.executable,'-s','-c','import time;time.sleep(60)']);pathlib.Path("+Program.Json.Serialize(pidFile)+").write_text(str(p.pid));time.sleep(60)";
            Process parent=null,child=null;
            try {
                using(var tree=new ProcessTree()) {
                    parent=Process.Start(new ProcessStartInfo(python,"-s -c "+Program.Quote(code)){CreateNoWindow=true,UseShellExecute=false});
                    tree.Attach(parent);
                    var until=DateTime.UtcNow.AddSeconds(8);
                    while(!File.Exists(pidFile)&&DateTime.UtcNow<until)Thread.Sleep(50);
                    Check(File.Exists(pidFile),"Child did not start");
                    child=Process.GetProcessById(Int32.Parse(File.ReadAllText(pidFile)));
                    Check(!child.HasExited,"Child exited before job close");
                }
                Check(parent.WaitForExit(5000),"Parent leaked after job close");
                Check(child.WaitForExit(5000),"Descendant leaked after job close");
                Console.WriteLine("PASS: private runtime, Unicode/space/quote argument round-trip, native parent and descendant cleanup.");
            } finally {
                foreach(var process in new[]{parent,child}) if(process!=null)try{if(!process.HasExited)process.Kill();process.Dispose();}catch(InvalidOperationException){}
                if(File.Exists(pidFile))File.Delete(pidFile);Directory.Delete(folder);
            }
            return 0;
        }
    }
}

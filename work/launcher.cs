using System;
using System.IO;
using System.Diagnostics;
using System.Windows.Forms;
class TypeT {
 [STAThread] static void Main(){
 try{
 var dir=Path.GetFullPath(Path.Combine(AppDomain.CurrentDomain.BaseDirectory,@"..\work"));
 var p=new ProcessStartInfo(Path.Combine(dir,@".venv\Scripts\pythonw.exe"),"desktop.py");
 p.WorkingDirectory=dir;p.UseShellExecute=false;
 using(var proc=Process.Start(p)){proc.WaitForExit();if(proc.ExitCode!=0)MessageBox.Show("Type T stopped unexpectedly. Please reopen the app.");}
 }catch(Exception){MessageBox.Show("Keep Type T in outputs beside its work folder.");}
 }
}

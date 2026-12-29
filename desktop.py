"""Windows launcher. The key is supplied at runtime, never built into the binary."""
import os
import sys
import socket
import subprocess
import tempfile
import threading
import webbrowser
from pathlib import Path
from tkinter import Tk, StringVar, ttk, messagebox

ROOT = Path(os.environ.get("LOCALAPPDATA",Path.home())) / "Prism"
PORT = int(os.getenv("PRISM_PORT","8765"))
ADDRESS = f"http://127.0.0.1:{PORT}/"


def launch():
    edge = Path(os.getenv("ProgramFiles(x86)","C:/Program Files (x86)")) / "Microsoft/Edge/Application/msedge.exe"
    if edge.is_file():
        subprocess.Popen([str(edge),"--app="+ADDRESS,"--no-first-run","--user-data-dir="+str(ROOT/"Browser")],
            env={k:v for k,v in os.environ.items() if k!="GEMINI_API_KEY"})
    else:
        webbrowser.open(ADDRESS)


def main():
    root=Tk()
    root.iconbitmap(str(Path(__file__).parent / "web" / "prism.ico"))
    root.title("Prism · Windows beta")
    root.resizable(False,False)
    box=ttk.Frame(root,padding=24)
    box.pack(fill="both",expand=True)
    ttk.Label(box,text="Prism",font=("Segoe UI",20,"bold")).pack(anchor="w")
    status=StringVar(value="Enter your Gemini API key. It stays in this process until you quit.")
    ttk.Label(box,textvariable=status,wraplength=390).pack(anchor="w",pady=12)
    key=ttk.Entry(box,width=56,show="*")
    key.pack(fill="x")
    key.focus()
    running=None

    def start():
        nonlocal running
        if running:
            launch()
            return
        token=key.get().strip() or os.getenv("GEMINI_API_KEY")
        if not token:
            status.set("Add a Gemini API key to start Prism.")
            return
        ROOT.mkdir(parents=True,exist_ok=True)
        import uvicorn
        import memory
        import app
        memory.ROOT=ROOT/"indexes"
        os.environ["GEMINI_API_KEY"]=token
        with socket.socket() as probe:
            try:
                probe.bind(("127.0.0.1",PORT))
            except OSError:
                status.set(f"Port {PORT} is busy. Close the running adapter or set PRISM_PORT.")
                return
        key.delete(0,"end")
        key.pack_forget()
        config=uvicorn.Config(app.app,host="127.0.0.1",port=PORT,log_config=None,access_log=False)
        running=uvicorn.Server(config)
        app.queue.start()
        thread=threading.Thread(target=running.run,daemon=True)
        thread.start()
        button.config(state="disabled")
        status.set("Starting Prism…")

        def check():
            if running.started:
                button.config(text="Open Prism",state="normal")
                status.set(f"Running at {ADDRESS}\nKeep this window open. Close it to stop Prism.")
                if not os.getenv("PRISM_TEST"):
                    launch()
            elif thread.is_alive():
                root.after(100,check)
            else:
                status.set("Startup failed. See the desktop log in LocalAppData/Prism.")
        check()

    def handle_error(kind,exc,trace):
        messagebox.showerror("Prism",str(exc)[:300])
    root.report_callback_exception=handle_error
    button=ttk.Button(box,text="Start Prism",command=start)
    button.pack(fill="x",pady=12)
    root.bind("<Return>",lambda _:start())
    if os.getenv("GEMINI_API_KEY"):
        root.after(50,start)
    root.mainloop()
    if running:
        running.should_exit=True


if __name__=="__main__":
    import multiprocessing
    multiprocessing.freeze_support()
    if sys.stdout is None:
        ROOT.mkdir(parents=True,exist_ok=True)
        sys.stdout=sys.stderr=(ROOT/"desktop.log").open("w",encoding="utf8")
    main()

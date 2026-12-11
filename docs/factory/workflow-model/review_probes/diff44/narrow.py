import sys, os, tempfile, shutil
sys.path.insert(0, os.getcwd())
import importlib.util
spec = importlib.util.spec_from_file_location("R", "rail_accept_dryrun.py")
src = open("rail_accept_dryrun.py").read().split("CASES = [")[0]
ns = {"__name__": "R"}; exec(compile(src, "rail_accept_dryrun.py", "exec"), ns)
PY_T = ns["PY_T"]; U = ["python3","-m","unittest"]
for argv in (U+["discover","-k","tally"], U+["discover",".","test_tally.py"], U+["discover","-p","test_tally.py"], U+["test_tally"], U+["discover","-s","-k"]):
    d = tempfile.mkdtemp()
    for n in ("test_tally.py","test_aaa.py"): open(os.path.join(d,n),"w").write(PY_T)
    print(argv[3:], "->", ns["check"](d, argv)); shutil.rmtree(d)

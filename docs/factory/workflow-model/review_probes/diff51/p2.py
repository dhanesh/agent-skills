import sys
D=__import__("os").path.dirname(__import__("os").path.dirname(__import__("os").path.dirname(__import__("os").path.abspath(__file__))))
sys.path.insert(0,D)
import io,contextlib
with contextlib.redirect_stdout(io.StringIO()):
    src=open(D+"/rail_accept_dryrun.py").read(); src=src[:src.index("CASES = [")]
    g={"__file__":D+"/rail_accept_dryrun.py","__name__":"m"}; exec(compile(src,"r","exec"),g)
import tempfile,os
def tree(files):
    d=tempfile.mkdtemp()
    for n,t in files.items(): open(os.path.join(d,n),"w").write(t)
    return d
print(g["check"](tree({"test_c.py":g["SUBOUT"]("FAILED (failures=1)\n")}),["python3","-m","unittest","discover"]))
# node: file passes a test but then exits 1 after
print(g["check"](tree({"a.test.js":"const {test}=require('node:test');test('x',()=>{});setTimeout(()=>{throw new Error('late')},10);\n"}),["node","--test"]))

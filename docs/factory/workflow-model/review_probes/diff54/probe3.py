exec(open("probe.py").read().split("# P1")[0])
JS="const {test}=require('node:test');\nconst a=require('assert');\nconst m=require('./lib.js');\ntest('f',()=>{\n  a.strictEqual(m.f(),1);\n});\n"
print("control lib-test.js", fin({"lib.js":O.JS_SRC,"lib-test.js":JS},{"lib.js":"exports.f = () => 2;\n"},N,where=("lib.js",)))
print("control tests.py", fin({"tally.py":SRC,"tests.py":OLD},{"tally.py":BROKEN},U,where=("tally.py",)))

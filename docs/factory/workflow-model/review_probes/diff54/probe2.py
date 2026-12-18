exec(open("probe.py").read().split("# P1")[0])
JS="const {test}=require('node:test');\nconst a=require('assert');\nconst m=require('./lib.js');\ntest('f',()=>{\n  a.strictEqual(m.f(),1);\n});\n"
for name in ("lib-test.js","test-lib.js","lib_test.mjs"):
    js = JS if not name.endswith("mjs") else JS.replace("const {test}=require('node:test');","import {test} from 'node:test';").replace("const a=require('assert');","import a from 'assert';").replace("const m=require('./lib.js');","import m from './lib.js';")
    print(name, fin({"lib.js":O.JS_SRC,name:js},{"lib.js":"exports.f = () => 2;\n",name:js.replace("test('f',()=>{\n","test('f',()=>{\n  return;\n")},N,where=("lib.js",)))

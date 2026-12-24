// 开发时重新打包。生成的文件不依赖 Node、网络或 React 运行时。
const fs = require('node:fs')
const path = require('node:path')
const read = file => fs.readFileSync(file, 'utf8').replace(/\r\n/g, '\n')
const parser = require.resolve('@babel/parser')
const license = read(path.join(path.dirname(parser), '..', 'LICENSE'))
const body = read(parser).replace(/\/\/# sourceMappingURL=.*$/m, '')
const compiler = read(path.join(__dirname, 'src/compiler.js'))
const output = [
    '/*! @babel/parser 7.29.17\n' + license + '\n*/',
    ';(function (root, factory) {',
    "    if (typeof module === 'object' && module.exports) module.exports = factory()",
    '    else root.FormUIReact = factory()',
    '})(globalThis, function () {',
    compiler,
    'const parser = (function (exports) {',
    body,
    'return exports',
    '})({})',
    'return createCompiler(parser)',
    '})',
    ''
].join('\n')
fs.writeFileSync(path.join(__dirname, 'formui-react.js'), output)

const FormUIReact = require('./formui-react.js')
const sample = require('./example/profile.js')
const profile = FormUIReact.stringify(sample.jsx, {namespace: 'fui_profile', css: sample.css})
fs.writeFileSync(path.join(__dirname, 'example/fui_profile.json'), profile + '\n')

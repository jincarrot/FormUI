// JSX 只经过语法分析。导出到资源包的是组件描述和允许的操作。
function createCompiler(parser) {
    'use strict'

    const events = new Set([
        'onClick', 'onMouseEnter', 'onMouseLeave', 'onMouseDown', 'onMouseUp', 'onMouseMove',
        'onTouchStart', 'onTouchMove', 'onTouchEnd', 'onTouchCancel', 'onChange', 'onInput',
        'onFocus', 'onBlur', 'onScroll', 'onSubmit', 'onMoveIn', 'onMoveOut', 'onReset',
        'onToggle', 'onBeforeToggle', 'onInvalid', 'onClose', 'onCancel', 'onKeyDown', 'onKeyUp',
        'onPointerDown', 'onPointerMove', 'onPointerUp', 'onPointerCancel', 'onWheel',
        'onGotPointerCapture', 'onLostPointerCapture', 'onDragStart', 'onDrag', 'onDragEnd', 'onDragCancel'
    ])
    const operators = new Set(['+', '-', '*', '/', '%', '===', '!==', '==', '!=',
        '<', '<=', '>', '>=', '&&', '||', '??'])
    const reserved = new Set(['__proto__', 'prototype', 'constructor'])
    const isFunction = node => ['FunctionDeclaration', 'FunctionExpression', 'ArrowFunctionExpression'].includes(node.type)

    function fail(node, message) {
        const position = node && node.loc && node.loc.start
        const error = new SyntaxError(position ? '第 ' + position.line + ' 行，第 ' +
            (position.column + 1) + ' 列  ' + message : message)
        if (position) {
            error.line = position.line
            error.column = position.column + 1
        }
        throw error
    }

    function identifier(node) {
        if (!node || node.type !== 'Identifier' || reserved.has(node.name)) {
            fail(node, '此处需要普通变量名')
        }
        return node.name
    }

    function property(node) {
        const name = node.type === 'StringLiteral' ? node.value : node.name
        if (!name || reserved.has(name)) fail(node, '不支持此属性名')
        return name
    }

    function member(node, name) {
        return node.type === 'MemberExpression' && !node.computed && node.property.name === name
    }

    function blockResult(fn) {
        if (fn.async || fn.generator) fail(fn, '暂不支持异步函数或生成器')
        if (fn.body.type !== 'BlockStatement') return fn.body
        const items = fn.body.body
        if (items.length !== 1 || items[0].type !== 'ReturnStatement' || !items[0].argument) {
            fail(fn, '此处的回调应直接返回一个表达式')
        }
        return items[0].argument
    }

    function jsxText(value) {
        const lines = value.replace(/\t/g, ' ').split(/\r\n?|\n/)
        return lines.map((line, i) => {
            if (i) line = line.trimStart()
            if (i !== lines.length - 1) line = line.trimEnd()
            return line
        }).filter(Boolean).join(' ')
    }

    class Component {
        constructor(names, hooks, react) {
            this.names = names
            this.hooks = hooks
            this.react = react
            this.locals = new Set()
            this.setters = new Set()
            this.children = new Set()
        }

        scope(names, read) {
            const previous = this.locals
            this.locals = new Set([...previous, ...names])
            const result = read()
            this.locals = previous
            return result
        }

        expression(node) {
            if (!node) fail(node, '表达式不能为空')
            const expr = value => this.expression(value)
            switch (node.type) {
                case 'StringLiteral':
                case 'BooleanLiteral':
                    return node.value
                case 'NumericLiteral':
                    if (!Number.isFinite(node.value)) fail(node, '数值超出范围')
                    return node.value
                case 'NullLiteral':
                    return null
                case 'Identifier':
                    if (node.name === 'undefined') return null
                    if (node.name === 'closeUI' && !this.locals.has(node.name)) return ['handler', '', [['close']]]
                    if (!this.locals.has(node.name)) fail(node, '未声明的变量 ' + node.name)
                    return ['read', node.name]
                case 'JSXElement':
                case 'JSXFragment':
                    return this.element(node)
                case 'JSXExpressionContainer':
                    return expr(node.expression)
                case 'TemplateLiteral': {
                    const parts = []
                    node.quasis.forEach((part, i) => {
                        if (part.value.cooked) parts.push(part.value.cooked)
                        if (node.expressions[i]) parts.push(expr(node.expressions[i]))
                    })
                    return ['text', parts]
                }
                case 'ObjectExpression': {
                    const result = Object.create(null)
                    for (const item of node.properties) {
                        if (item.type !== 'ObjectProperty' || item.computed) fail(item, '对象只支持静态字段')
                        result[property(item.key)] = expr(item.value)
                    }
                    return ['dict', result]
                }
                case 'ArrayExpression':
                    return ['list', node.elements.map(expr)]
                case 'MemberExpression':
                case 'OptionalMemberExpression':
                    return ['at', expr(node.object), node.computed ? expr(node.property) : property(node.property)]
                case 'BinaryExpression':
                case 'LogicalExpression':
                    if (!operators.has(node.operator)) fail(node, '不支持运算符 ' + node.operator)
                    return ['op', node.operator, expr(node.left), expr(node.right)]
                case 'UnaryExpression':
                    if (!['!', '-', '+'].includes(node.operator)) fail(node, '不支持一元运算符 ' + node.operator)
                    return ['unary', node.operator, expr(node.argument)]
                case 'ConditionalExpression':
                    return ['cond', expr(node.test), expr(node.consequent), expr(node.alternate)]
                case 'ArrowFunctionExpression':
                case 'FunctionExpression':
                case 'FunctionDeclaration':
                    return this.handler(node)
                case 'CallExpression': {
                    const args = node.arguments
                    if (member(node.callee, 'map') && args.length === 1 && isFunction(args[0])) {
                        const fn = args[0]
                        const params = fn.params.map(identifier)
                        if (params.length > 2) fail(fn, 'map 只支持元素和索引两个参数')
                        const items = expr(node.callee.object)
                        const content = this.scope(params, () => expr(blockResult(fn)))
                        return ['map', items, params[0] || '', params[1] || '', content]
                    }
                    if (node.callee.type === 'Identifier' && node.callee.name === 'String' && args.length === 1) {
                        return ['text', [expr(args[0])]]
                    }
                    fail(node, '表达式中只支持数组 map 和 String，状态更新请放入事件回调')
                    break
                }
                default:
                    fail(node, '暂不支持 ' + node.type)
            }
        }

        element(node) {
            let tag = ''
            const attrs = Object.create(null)
            if (node.type === 'JSXElement') {
                const opening = node.openingElement
                const name = opening.name
                if (name.type === 'JSXMemberExpression' && this.react.has(name.object.name) &&
                    name.property.name === 'Fragment') {
                    tag = ''
                } else if (name.type === 'JSXIdentifier') {
                    tag = name.name === 'Fragment' ? '' : name.name
                } else {
                    fail(name, '请使用普通标签、组件名或 React.Fragment')
                }
                if (tag === 'ItemRenderer' && !this.names.has(tag)) tag = 'item'
                if (tag === 'item' && node.children.some(child =>
                    !(child.type === 'JSXText' && !child.value.trim()) &&
                    !(child.type === 'JSXExpressionContainer' && child.expression.type === 'JSXEmptyExpression'))) {
                    fail(name, '物品请使用自闭合标签 <item />，把数量、耐久等作为属性传入')
                }
                if (/^[A-Z]/.test(tag)) {
                    if (!this.names.has(tag)) fail(name, '找不到组件 ' + tag)
                    this.children.add(tag)
                } else if (['script', 'iframe', 'object', 'embed', 'link', 'meta'].includes(tag)) {
                    fail(name, '不支持标签 ' + tag)
                }
                for (const attr of opening.attributes) {
                    if (attr.type !== 'JSXAttribute') fail(attr, '请逐项声明属性，暂不支持展开')
                    const key = property(attr.name)
                    if (key === 'dangerouslySetInnerHTML' || key === 'ref') fail(attr, '不支持属性 ' + key)
                    if (/^on[A-Z]/.test(key) && !events.has(key.replace(/Capture$/, '')) && !this.names.has(tag)) {
                        fail(attr, '未知事件 ' + key)
                    }
                    if (/^on[A-Z]/.test(key) && (!attr.value || attr.value.type !== 'JSXExpressionContainer')) {
                        fail(attr, '事件属性请使用 JSX 回调')
                    }
                    attrs[key] = attr.value ? this.expression(attr.value) : true
                }
            }
            const children = []
            for (const child of node.children) {
                if (child.type === 'JSXText') {
                    const text = jsxText(child.value)
                    if (text) children.push(text)
                } else if (!(child.type === 'JSXExpressionContainer' && child.expression.type === 'JSXEmptyExpression')) {
                    children.push(this.expression(child))
                }
            }
            return ['node', tag, attrs, children]
        }

        handler(fn) {
            if (fn.async || fn.generator) fail(fn, '事件暂不支持异步函数和生成器')
            if (fn.params.length > 1 || fn.params[0]?.type === 'ObjectPattern') {
                const bindings = []
                fn.params.forEach((param, index) => {
                    if (param.type === 'ObjectPattern') {
                        for (const item of param.properties) {
                            if (item.type !== 'ObjectProperty' || item.computed) fail(item, '请使用普通事件字段解构')
                            bindings.push([identifier(item.value), index, property(item.key)])
                        }
                    } else bindings.push([identifier(param), index, null])
                })
                const locals = bindings.map(item => item[0])
                const event = fn.params[0].type === 'Identifier' ? fn.params[0].name : ''
                return ['handler', bindings, this.scope(locals, () => this.actions(fn.body, event))]
            }
            const event = fn.params.length ? identifier(fn.params[0]) : ''
            return ['handler', event, this.scope([event], () => this.actions(fn.body, event))]
        }

        actions(node, event) {
            if (node.type === 'BlockStatement') return node.body.flatMap(item => this.actions(item, event))
            if (node.type === 'ExpressionStatement') return this.actions(node.expression, event)
            if (node.type === 'EmptyStatement') return []
            if (node.type === 'IfStatement') {
                return [['if', this.expression(node.test), this.actions(node.consequent, event),
                    node.alternate ? this.actions(node.alternate, event) : []]]
            }
            if (node.type !== 'CallExpression') fail(node, '事件支持设置状态、if、关闭界面及调用已声明的回调')
            const callee = node.callee
            const args = node.arguments
            if (callee.type === 'Identifier' && this.setters.has(callee.name)) {
                if (args.length !== 1) fail(node, '状态设置函数接收一个值')
                if (!isFunction(args[0])) return [['set', callee.name, this.expression(args[0])]]
                const fn = args[0]
                if (fn.params.length !== 1) fail(fn, '函数式更新需要一个旧值参数')
                const param = identifier(fn.params[0])
                return [['update', callee.name, param, this.scope([param], () => this.expression(blockResult(fn)))]]
            }
            if (callee.type === 'Identifier' && callee.name === 'closeUI' && !args.length) return [['close']]
            if (callee.type === 'MemberExpression' && !callee.computed && callee.object.name === event &&
                ['preventDefault', 'stopPropagation'].includes(callee.property.name) && !args.length) {
                return [[callee.property.name]]
            }
            if (args.length > 1) return [['callArgs', this.expression(callee), args.map(arg => this.expression(arg))]]
            return [['call', this.expression(callee), args.length ? this.expression(args[0]) : null]]
        }

        compile(fn, globals) {
            if (fn.async || fn.generator || fn.params.length > 1) fail(fn, '组件只接收一个 props 参数')
            const param = fn.params[0]
            const props = Object.create(null)
            if (param && param.type === 'ObjectPattern') {
                for (const item of param.properties) {
                    if (item.type !== 'ObjectProperty' || item.computed) fail(item, '请使用普通 props 解构')
                    const value = item.value
                    const fallback = value.type === 'AssignmentPattern'
                    const name = identifier(fallback ? value.left : value)
                    props[name] = [property(item.key), fallback ? this.expression(value.right) : null]
                    this.locals.add(name)
                }
            } else if (param) {
                this.locals.add(identifier(param))
            }
            const body = fn.body.type === 'BlockStatement' ? fn.body.body.slice() : []
            const last = fn.body.type === 'BlockStatement' ? body.pop() : fn.body
            if (!last || (fn.body.type === 'BlockStatement' && last.type !== 'ReturnStatement')) {
                fail(fn, '组件最后需要 return JSX')
            }
            const init = []
            for (const statement of [...globals, ...body]) {
                if (statement.type === 'FunctionDeclaration') {
                    const name = identifier(statement.id)
                    init.push(['let', name, this.handler(statement)])
                    this.locals.add(name)
                    continue
                }
                if (statement.type === 'EmptyStatement') continue
                if (statement.type !== 'VariableDeclaration') fail(statement, '组件中支持声明常量、useState 和事件函数')
                for (const declaration of statement.declarations) {
                    const value = declaration.init
                    if (!value) fail(declaration, '请提供初始值')
                    const call = value.type === 'CallExpression' && value.callee
                    if (call && ((call.type === 'Identifier' && this.hooks.has(call.name)) ||
                        (member(call, 'useState') && this.react.has(call.object.name)))) {
                        const names = declaration.id
                        if (names.type !== 'ArrayPattern' || names.elements.length !== 2 || value.arguments.length > 1) {
                            fail(declaration, '请使用 const [value, setValue] = useState(初始值)')
                        }
                        const name = identifier(names.elements[0])
                        const setter = identifier(names.elements[1])
                        const arg = value.arguments[0]
                        const initial = arg && isFunction(arg) ? blockResult(arg) : arg
                        init.push(['state', name, setter, initial ? this.expression(initial) : null])
                        this.setters.add(setter)
                        this.locals.add(name)
                    } else {
                        const name = identifier(declaration.id)
                        init.push(['let', name, this.expression(value)])
                        this.locals.add(name)
                    }
                }
            }
            const result = last.type === 'ReturnStatement' ? last.argument : last
            return {param: param && param.name || '', props, init, body: this.expression(result)}
        }
    }

    function program(source, options) {
        const ast = parser.parse(source, {sourceType: 'module', plugins: ['jsx']})
        const hooks = new Set(['useState'])
        const react = new Set(['React'])
        const components = new Map()
        const globals = []
        let main = ''
        for (const statement of ast.program.body) {
            if (statement.type === 'ImportDeclaration') {
                if (statement.source.value !== 'react') fail(statement, '只支持从 react 导入，样式请放进 CSS 输入框')
                for (const item of statement.specifiers) {
                    if (item.type !== 'ImportSpecifier' || item.imported.name === 'default') react.add(item.local.name)
                    else if (item.imported.name === 'useState') hooks.add(item.local.name)
                    else if (item.imported.name !== 'Fragment' || item.local.name !== 'Fragment') {
                        fail(item, '目前支持 React、Fragment 和 useState')
                    }
                }
                continue
            }
            const exported = statement.type === 'ExportDefaultDeclaration'
            const node = exported || statement.type === 'ExportNamedDeclaration' ? statement.declaration : statement
            if (!node) fail(statement, '请直接导出函数组件')
            if (exported && node.type === 'Identifier') {
                main = node.name
            } else if (isFunction(node)) {
                const name = node.id ? identifier(node.id) : 'App'
                components.set(name, node)
                if (exported) main = name
            } else if (node.type === 'VariableDeclaration') {
                for (const item of node.declarations) {
                    const name = identifier(item.id)
                    if (item.init && isFunction(item.init) && /^[A-Z]/.test(name)) components.set(name, item.init)
                    else globals.push({type: 'VariableDeclaration', declarations: [item]})
                }
            } else if (node.type === 'ExpressionStatement' && ['JSXElement', 'JSXFragment'].includes(node.expression.type)) {
                if (components.has('App')) fail(node, '请只保留一个入口')
                components.set('App', {params: [], body: node.expression})
            } else if (node.type !== 'EmptyStatement') {
                fail(node, '顶层只接受 React 导入、常量、函数组件或一段 JSX')
            }
        }
        const entry = options.entry || main || (components.has('App') ? 'App' : components.keys().next().value)
        if (!components.has(entry)) fail(null, '没有找到入口组件 ' + (entry || 'App'))
        const output = Object.create(null)
        const path = new Set()
        function visit(name) {
            if (path.has(name)) fail(components.get(name), '不能递归渲染组件 ' + name)
            if (output[name]) return
            path.add(name)
            const compiler = new Component(components, hooks, react)
            output[name] = compiler.compile(components.get(name), globals)
            compiler.children.forEach(visit)
            path.delete(name)
        }
        visit(entry)
        return {version: 1, entry, components: output, css: options.css || ''}
    }

    function treeProgram(tree, options) {
        let svg = 0
        function literal(value) {
            if (Array.isArray(value)) return ['list', value.map(literal)]
            if (value && typeof value === 'object') {
                const fields = Object.create(null)
                for (const [key, item] of Object.entries(value)) {
                    if (!reserved.has(key)) fields[key] = literal(item)
                }
                return ['dict', fields]
            }
            if (value == null || ['string', 'boolean', 'number'].includes(typeof value)) return value
            fail(null, '请将属性转换为 JSON 数据，事件只保留绑定名')
        }
        function visit(node) {
            if (Array.isArray(node)) return ['node', '', {}, node.map(visit)]
            if (node == null || typeof node !== 'object') return literal(node)
            const type = node.tag || node.type || node.tagName
            if (type === '#text') return String(node.text ?? node.value ?? '')
            if (typeof type !== 'string' || !/^[a-z][\w:-]*$/i.test(type)) fail(null, '需要已展开的元素标签')
            const tag = type.toLowerCase()
            if (['script', 'iframe', 'object', 'embed'].includes(tag)) fail(null, '不支持标签 ' + tag)
            const attributes = {...node.attributes, ...node.props}
            const children = node.children ?? attributes.children ?? []
            delete attributes.children
            if (node.attributes) attributes._html = true
            if (tag === 'svg' && node.svg) {
                attributes.src = 'inline/' + svg++ + '.svg'
                if (/currentcolor/i.test(node.svg)) attributes.tint = 'currentColor'
            }
            if (node.key != null) attributes.key = node.key
            const props = Object.create(null)
            for (const [key, value] of Object.entries(attributes)) {
                if (reserved.has(key) || key === 'dangerouslySetInnerHTML') continue
                props[key] = literal(value)
            }
            return ['node', tag, props, (Array.isArray(children) ? children : [children]).map(visit)]
        }
        const definition = {param: '', props: {}, init: [], body: visit(tree)}
        return {version: 1, entry: 'Document', components: {Document: definition}, css: options.css || ''}
    }

    function compile(source, options = {}) {
        const namespace = options.namespace === undefined ? 'fui_app' : options.namespace
        if (typeof namespace !== 'string' || !/^[a-zA-Z_][a-zA-Z0-9_]{0,63}$/.test(namespace)) {
            fail(null, '命名空间应以字母或下划线开头，最多 64 位，只能包含字母、数字和下划线')
        }
        const tree = source && typeof source === 'object'
        if (!tree && (typeof source !== 'string' || !source.trim())) fail(null, '请先输入 JSX 或元素树')
        if (options.css != null && typeof options.css !== 'string') fail(null, 'css 必须是字符串')
        const data = tree ? treeProgram(source, options) : program(source, options)
        // 避免颜色码、文本绑定和本地化改变载荷。JSON 解码后还原原字符。
        const payload = JSON.stringify(data).replace(/[^\x20-\x7e]|[$#%]/g,
            ch => '\\u' + ch.charCodeAt(0).toString(16).padStart(4, '0'))
        if (payload.length > 262144) fail(null, '导出内容超过 256 KiB，请拆分组件或缩短样式')
        const panel = () => [{['panel@' + namespace + '.content']: {}}]
        const jsonUI = {
            namespace,
            content: {
                type: 'panel', anchor_from: 'top_left', anchor_to: 'top_left', size: ['100%', '100%'],
                controls: [{react_data: {
                    type: 'label', anchor_from: 'top_left', anchor_to: 'top_left',
                    offset: [-100000, -100000], size: [1, 1], visible: false,
                    localize: false, text: 'FUIR1|' + payload
                }}]
            },
            screen: {type: 'screen', is_showing_menu: true, controls: panel()},
            hud: {type: 'panel', size: ['100%', '100%'], controls: panel()}
        }
        return {
            namespace, jsonUI, fileName: namespace + '.json', uiDef: 'ui/' + namespace + '.json',
            entry: data.entry, components: Object.keys(data.components)
        }
    }

    function toJSONUI(source, options) {
        return compile(source, options).jsonUI
    }

    function stringify(source, options, space = 2) {
        return JSON.stringify(toJSONUI(source, options), null, space)
    }

    // 组件完成渲染后取宿主元素。事件只导出绑定名，不序列化函数或内联脚本。
    function capture(root, bindings) {
        function visit(node) {
            if (node.nodeType === 3) return node.nodeValue
            if (node.nodeType === 11 || node.nodeType === 9) {
                return Array.from(node.childNodes, visit).filter(item => item != null)
            }
            if (node.nodeType !== 1 || node.localName === 'script') return null
            const tag = node.localName
            const attributes = Object.create(null)
            for (const {name, value} of node.attributes) {
                if (!/^on/i.test(name) && !reserved.has(name)) attributes[name] = value
            }
            if (['input', 'select', 'textarea', 'progress'].includes(tag)) attributes.value = node.value
            for (const key of ['disabled', 'selected', 'checked']) {
                if (typeof node[key] !== 'boolean') continue
                if (node[key]) attributes[key] = ''
                else delete attributes[key]
            }
            const result = {tag, attributes}
            if (bindings) {
                const props = bindings(node)
                if (props) result.props = props
            }
            if (tag === 'svg') {
                result.svg = node.outerHTML
            } else {
                result.children = Array.from(node.childNodes, visit).filter(item => item != null)
            }
            return result
        }
        return visit(root)
    }

    return Object.freeze({compile, toJSONUI, stringify, capture})
}

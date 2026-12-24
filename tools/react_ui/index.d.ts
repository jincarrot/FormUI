export interface Options {
    namespace?: string
    entry?: string
    css?: string
}

export interface JSONUI {
    namespace: string
    content: Record<string, unknown>
    screen: Record<string, unknown>
    hud: Record<string, unknown>
}

export interface Result {
    namespace: string
    jsonUI: JSONUI
    fileName: string
    uiDef: string
    entry: string
    components: string[]
}

export interface HostElement {
    tag: string
    attributes: Record<string, string | number>
    props?: Record<string, unknown>
    children?: (HostElement | string)[]
    svg?: string
}

export function capture(root: Element, bindings?: (node: Element) => Record<string, unknown> | void): HostElement
export function capture(root: Document | DocumentFragment, bindings?: (node: Element) => Record<string, unknown> | void): (HostElement | string)[]
export function compile(source: string | HostElement | (HostElement | string)[], options?: Options): Result
export function toJSONUI(source: string | HostElement | (HostElement | string)[], options?: Options): JSONUI
export function stringify(source: string | HostElement | (HostElement | string)[], options?: Options, space?: number | string): string

declare const FormUIReact: {
    capture: typeof capture
    compile: typeof compile
    toJSONUI: typeof toJSONUI
    stringify: typeof stringify
}
export default FormUIReact

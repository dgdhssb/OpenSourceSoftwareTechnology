declare module '@citation-js/core' {
  export const plugins: {
    config: { get(name: '@bibtex'): { format: { asciiOnly: boolean; useIdAsLabel: boolean } } }
  }
  export class Cite {
    constructor(data: unknown)
    data: Record<string, any>[]
    format(format: 'bibtex' | 'ris'): string
  }
}

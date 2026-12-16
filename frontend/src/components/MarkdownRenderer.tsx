import React, { useState } from 'react'
import { AlertTriangle, Check, CheckCircle2, Copy, FileText, XCircle } from 'lucide-react'
import type { CitationDetail } from '../types/workbench'

interface MarkdownRendererProps {
  content: string
  citations?: CitationDetail[]
  onSelectCitation?: (citation: CitationDetail) => void
  streaming?: boolean
}

const CITATION_REGEX =
  /(\[(?:Source(?:\s+\d+)?:?\s*)?[a-zA-Z0-9_\-.]+\.(?:pdf|docx|xlsx|csv|txt|md|png|jpg|jpeg|webp|tiff|bmp)(?:\s*[,|]\s*(?:Page|p\.?):?\s*\d+)?(?:[^\]]*)?\])/gi

const KEYWORDS = new Set([
  'async', 'await', 'break', 'case', 'catch', 'class', 'const', 'continue', 'def', 'default',
  'delete', 'elif', 'else', 'enum', 'except', 'export', 'extends', 'false', 'False', 'finally',
  'for', 'from', 'function', 'if', 'implements', 'import', 'in', 'interface', 'is', 'lambda',
  'let', 'match', 'new', 'None', 'null', 'or', 'and', 'not', 'pass', 'private', 'public',
  'raise', 'return', 'select', 'SELECT', 'FROM', 'WHERE', 'JOIN', 'INSERT', 'INTO', 'VALUES',
  'UPDATE', 'SET', 'DELETE', 'CREATE', 'TABLE', 'ORDER', 'BY', 'GROUP', 'LIMIT', 'AS', 'ON',
  'switch', 'throw', 'true', 'True', 'try', 'type', 'typeof', 'undefined', 'var', 'void',
  'while', 'with', 'yield',
])

function highlightCodeLine(line: string, lang: string): React.ReactNode[] {
  const lowerLang = lang.toLowerCase()
  const isSql = lowerLang === 'sql'
  const isPyOrBash = ['py', 'python', 'bash', 'sh', 'zsh', 'yaml', 'yml'].includes(lowerLang)
  const tokenRegex = isPyOrBash
    ? /(#.*$|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|\b\d+(?:\.\d+)?\b|\b[A-Za-z_][A-Za-z0-9_]*\b)/g
    : isSql
      ? /(--.*$|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|\b\d+(?:\.\d+)?\b|\b[A-Za-z_][A-Za-z0-9_]*\b)/g
      : /(\/\/.*$|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|`(?:\\.|[^`\\])*`|\b\d+(?:\.\d+)?\b|\b[A-Za-z_][A-Za-z0-9_]*\b)/g

  const out: React.ReactNode[] = []
  let lastIndex = 0
  let match: RegExpExecArray | null
  let key = 0

  while ((match = tokenRegex.exec(line)) !== null) {
    if (match.index > lastIndex) {
      out.push(line.slice(lastIndex, match.index))
    }
    const tok = match[0]
    let cls = ''
    if (tok.startsWith('#') || tok.startsWith('//') || tok.startsWith('--')) {
      cls = 'text-neutral-500 italic'
    } else if (tok.startsWith('"') || tok.startsWith("'") || tok.startsWith('`')) {
      cls = 'text-emerald-300'
    } else if (/^\d/.test(tok)) {
      cls = 'text-purple-300'
    } else if (KEYWORDS.has(tok) || (isSql && KEYWORDS.has(tok.toUpperCase()))) {
      cls = 'text-amber-300 font-medium'
    } else if (/^[A-Z][A-Za-z0-9_]*$/.test(tok)) {
      cls = 'text-cyan-300'
    }
    out.push(
      cls ? (
        <span key={key++} className={cls}>
          {tok}
        </span>
      ) : (
        <React.Fragment key={key++}>{tok}</React.Fragment>
      ),
    )
    lastIndex = match.index + tok.length
  }

  if (lastIndex < line.length) {
    out.push(line.slice(lastIndex))
  }
  return out.length ? out : [line]
}

const CodeBlock: React.FC<{ language: string; code: string }> = ({ language, code }) => {
  const [copied, setCopied] = useState(false)
  const label = language.trim() || 'code'
  const lines = code.replace(/\r?\n$/, '').split(/\r?\n/)

  const copyCode = async () => {
    try {
      await navigator.clipboard.writeText(code)
      setCopied(true)
      window.setTimeout(() => setCopied(false), 1800)
    } catch {
      setCopied(false)
    }
  }

  return (
    <div className="my-3 overflow-hidden rounded-xl border border-white/10 bg-[#0b0e12]">
      <div className="flex items-center justify-between border-b border-white/10 bg-white/[0.04] px-3.5 py-1.5 text-[11px] text-neutral-400">
        <span className="font-mono uppercase tracking-wider text-neutral-300">{label}</span>
        <button
          type="button"
          onClick={() => void copyCode()}
          className="inline-flex items-center gap-1 rounded px-2 py-0.5 text-[11px] text-neutral-300 hover:bg-white/10 hover:text-white"
        >
          {copied ? <Check className="h-3 w-3 text-emerald-400" /> : <Copy className="h-3 w-3" />}
          <span>{copied ? 'Copied' : 'Copy'}</span>
        </button>
      </div>
      <pre className="overflow-x-auto p-3.5 font-mono text-[13px] leading-6 text-neutral-100">
        <code>
          {lines.map((line, idx) => (
            <div key={idx} className="whitespace-pre">
              {highlightCodeLine(line, label)}
            </div>
          ))}
        </code>
      </pre>
    </div>
  )
}

function renderCitationBadge(
  part: string,
  key: React.Key,
  citations: CitationDetail[],
  onSelectCitation?: (citation: CitationDetail) => void,
) {
  const matched = citations.find((d) => d.citation_text.toLowerCase() === part.toLowerCase())
  const isSupported = matched?.status === 'SUPPORTED'
  const isMismatch = matched?.status === 'UNSUPPORTED_NUMERIC'
  const isFabricated =
    matched?.status === 'FABRICATED_SOURCE' ||
    matched?.status === 'FABRICATED_PAGE' ||
    matched?.status === 'EMPTY_RETRIEVAL'

  return (
    <button
      key={key}
      type="button"
      onClick={() => {
        if (!onSelectCitation) return
        if (matched) {
          onSelectCitation(matched)
        } else {
          onSelectCitation({
            citation_text: part,
            source_file: part.replace(/[[\]]/g, ''),
            associated_sentence: '',
            status: 'UNVERIFIABLE_SEMANTIC',
            reason: 'Citation inspected directly from synthesized response.',
          })
        }
      }}
      className={`inline-flex items-center gap-1 mx-1 px-2 py-0.5 rounded text-xs font-mono font-medium transition-all cursor-pointer border ${
        isSupported
          ? 'bg-emerald-950/80 text-emerald-300 border-emerald-700 hover:bg-emerald-900 shadow-sm'
          : isMismatch
            ? 'bg-amber-950/80 text-amber-300 border-amber-700 hover:bg-amber-900 shadow-sm'
            : isFabricated
              ? 'bg-red-950/80 text-red-300 border-red-700 hover:bg-red-900 shadow-sm'
              : 'bg-neutral-800 text-blue-300 border-neutral-700 hover:bg-neutral-700 shadow-sm'
      }`}
      title="Click to inspect source chunk, dense/sparse similarity, and grounding evidence"
    >
      {isSupported ? (
        <CheckCircle2 className="h-3 w-3 text-emerald-400" />
      ) : isMismatch ? (
        <AlertTriangle className="h-3 w-3 text-amber-400" />
      ) : isFabricated ? (
        <XCircle className="h-3 w-3 text-red-400" />
      ) : (
        <FileText className="h-3 w-3 text-blue-400" />
      )}
      <span>{part}</span>
    </button>
  )
}

function renderInlineFormatting(
  text: string,
  citations: CitationDetail[],
  onSelectCitation?: (citation: CitationDetail) => void,
): React.ReactNode[] {
  const segments = text.split(CITATION_REGEX)
  const nodes: React.ReactNode[] = []
  let key = 0

  for (const segment of segments) {
    if (!segment) continue
    if (segment.match(CITATION_REGEX)) {
      nodes.push(renderCitationBadge(segment, `cit-${key++}`, citations, onSelectCitation))
      continue
    }

    const inlineRegex = /(\*\*[^*\n]+\*\*|__[^_\n]+__|`[^`\n]+`|\*[^*\n]+\*|\[[^\]\n]+\]\((?:https?:\/\/|\/)[^)\s]+\))/g
    let last = 0
    let m: RegExpExecArray | null
    while ((m = inlineRegex.exec(segment)) !== null) {
      if (m.index > last) {
        nodes.push(segment.slice(last, m.index))
      }
      const tok = m[0]
      if ((tok.startsWith('**') && tok.endsWith('**')) || (tok.startsWith('__') && tok.endsWith('__'))) {
        nodes.push(
          <strong key={`b-${key++}`} className="font-semibold text-white">
            {tok.slice(2, -2)}
          </strong>,
        )
      } else if (tok.startsWith('`') && tok.endsWith('`')) {
        nodes.push(
          <code key={`c-${key++}`} className="rounded bg-white/10 px-1.5 py-0.5 font-mono text-[13px] text-amber-200">
            {tok.slice(1, -1)}
          </code>,
        )
      } else if (tok.startsWith('*') && tok.endsWith('*')) {
        nodes.push(
          <em key={`i-${key++}`} className="italic text-neutral-200">
            {tok.slice(1, -1)}
          </em>,
        )
      } else if (tok.startsWith('[')) {
        const linkMatch = /^\[([^\]]+)\]\(((?:https?:\/\/|\/)[^)]+)\)$/.exec(tok)
        if (linkMatch) {
          const [, label, href] = linkMatch
          nodes.push(
            <a
              key={`a-${key++}`}
              href={href}
              target={href.startsWith('http') ? '_blank' : undefined}
              rel={href.startsWith('http') ? 'noopener noreferrer' : undefined}
              className="text-amber-300 underline underline-offset-2 hover:text-amber-200"
            >
              {label}
            </a>,
          )
        } else {
          nodes.push(tok)
        }
      }
      last = m.index + tok.length
    }
    if (last < segment.length) {
      nodes.push(segment.slice(last))
    }
  }
  return nodes
}

function isTableSeparator(line: string): boolean {
  const trimmed = line.trim()
  if (!trimmed.includes('|')) return false
  const cells = trimmed.replace(/^\|/, '').replace(/\|$/, '').split('|')
  return cells.length >= 1 && cells.every((c) => /^:?-{2,}:?$/.test(c.trim()))
}

function splitTableRow(line: string): string[] {
  return line
    .trim()
    .replace(/^\|/, '')
    .replace(/\|$/, '')
    .split('|')
    .map((cell) => cell.trim())
}

function renderMarkdownBlocks(
  text: string,
  citations: CitationDetail[],
  onSelectCitation?: (citation: CitationDetail) => void,
): React.ReactNode[] {
  const lines = text.split(/\r?\n/)
  const out: React.ReactNode[] = []
  let i = 0
  let key = 0

  while (i < lines.length) {
    const line = lines[i]
    const trimmed = line.trim()

    if (!trimmed) {
      i++
      continue
    }

    // Horizontal rule
    if (/^(-{3,}|\*{3,}|_{3,})$/.test(trimmed)) {
      out.push(<hr key={`hr-${key++}`} className="my-4 border-white/15" />)
      i++
      continue
    }

    // Heading
    const headingMatch = /^(#{1,4})\s+(.+)$/.exec(trimmed)
    if (headingMatch) {
      const level = headingMatch[1].length
      const body = renderInlineFormatting(headingMatch[2], citations, onSelectCitation)
      const cls =
        level === 1
          ? 'mt-4 mb-2 text-xl font-bold text-white'
          : level === 2
            ? 'mt-4 mb-2 text-lg font-semibold text-white'
            : level === 3
              ? 'mt-3 mb-1.5 text-base font-semibold text-amber-200'
              : 'mt-2.5 mb-1 text-sm font-semibold text-neutral-200'
      out.push(
        <div key={`h-${key++}`} className={cls} role="heading" aria-level={level}>
          {body}
        </div>,
      )
      i++
      continue
    }

    // Markdown table
    if (line.includes('|') && i + 1 < lines.length && isTableSeparator(lines[i + 1])) {
      const headers = splitTableRow(line)
      i += 2
      const rows: string[][] = []
      while (i < lines.length && lines[i].includes('|') && lines[i].trim()) {
        rows.push(splitTableRow(lines[i]))
        i++
      }
      out.push(
        <div key={`tbl-${key++}`} className="my-3 overflow-x-auto rounded-xl border border-white/10">
          <table className="w-full border-collapse text-left text-xs sm:text-sm">
            <thead className="bg-white/[0.05] text-neutral-200">
              <tr>
                {headers.map((h, hIdx) => (
                  <th key={hIdx} className="border-b border-white/10 px-3 py-2 font-semibold">
                    {renderInlineFormatting(h, citations, onSelectCitation)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-white/10">
              {rows.map((row, rIdx) => (
                <tr key={rIdx} className="hover:bg-white/[0.02]">
                  {headers.map((_, cIdx) => (
                    <td key={cIdx} className="px-3 py-2 text-neutral-300">
                      {renderInlineFormatting(row[cIdx] ?? '', citations, onSelectCitation)}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>,
      )
      continue
    }

    // Blockquote & GitHub-style alerts ([!CAUTION], [!WARNING], [!IMPORTANT], [!TIP], [!NOTE])
    if (trimmed.startsWith('>')) {
      const quoteLines: string[] = []
      while (i < lines.length && lines[i].trim().startsWith('>')) {
        quoteLines.push(lines[i].trim().replace(/^>\s?/, ''))
        i++
      }
      const alertMatch = /^\[!(CAUTION|WARNING|IMPORTANT|TIP|NOTE)\]\s*$/i.exec(quoteLines[0] ?? '')
      if (alertMatch) {
        const kind = alertMatch[1].toUpperCase()
        const bodyLines = quoteLines.slice(1).filter((l) => l.trim() !== '')
        const palette =
          kind === 'CAUTION'
            ? 'border-red-500/70 bg-red-950/35 text-red-100'
            : kind === 'WARNING'
              ? 'border-amber-400/70 bg-amber-950/35 text-amber-100'
              : kind === 'TIP'
                ? 'border-emerald-400/70 bg-emerald-950/30 text-emerald-100'
                : 'border-cyan-400/70 bg-cyan-950/30 text-cyan-100'
        const labelColor =
          kind === 'CAUTION'
            ? 'text-red-300'
            : kind === 'WARNING'
              ? 'text-amber-300'
              : kind === 'TIP'
                ? 'text-emerald-300'
                : 'text-cyan-300'
        out.push(
          <div key={`alert-${key++}`} className={`my-3 rounded-r-xl border-l-4 px-4 py-3 text-sm ${palette}`}>
            <div className={`mb-1 text-xs font-bold uppercase tracking-wider ${labelColor}`}>{kind}</div>
            <div className="space-y-1">
              {bodyLines.map((ql, qIdx) => (
                <p key={qIdx} className="leading-6">
                  {renderInlineFormatting(ql, citations, onSelectCitation)}
                </p>
              ))}
            </div>
          </div>,
        )
        continue
      }
      out.push(
        <blockquote
          key={`bq-${key++}`}
          className="my-3 border-l-2 border-amber-400/70 bg-white/[0.03] px-4 py-2 text-sm text-neutral-300"
        >
          {quoteLines.map((ql, qIdx) => (
            <p key={qIdx} className="leading-6">
              {renderInlineFormatting(ql, citations, onSelectCitation)}
            </p>
          ))}
        </blockquote>,
      )
      continue
    }

    // Unordered list
    if (/^\s*[-*•]\s+/.test(line)) {
      const items: string[] = []
      while (i < lines.length && /^\s*[-*•]\s+/.test(lines[i])) {
        items.push(lines[i].replace(/^\s*[-*•]\s+/, ''))
        i++
      }
      out.push(
        <ul key={`ul-${key++}`} className="my-2 list-disc space-y-1.5 pl-5 text-[15px] leading-7 text-neutral-100">
          {items.map((item, idx) => (
            <li key={idx}>{renderInlineFormatting(item, citations, onSelectCitation)}</li>
          ))}
        </ul>,
      )
      continue
    }

    // Ordered list
    if (/^\s*\d+[.)]\s+/.test(line)) {
      const items: string[] = []
      while (i < lines.length && /^\s*\d+[.)]\s+/.test(lines[i])) {
        items.push(lines[i].replace(/^\s*\d+[.)]\s+/, ''))
        i++
      }
      out.push(
        <ol key={`ol-${key++}`} className="my-2 list-decimal space-y-1.5 pl-5 text-[15px] leading-7 text-neutral-100">
          {items.map((item, idx) => (
            <li key={idx}>{renderInlineFormatting(item, citations, onSelectCitation)}</li>
          ))}
        </ol>,
      )
      continue
    }

    // Paragraph (collect contiguous non-structural lines)
    const paraLines: string[] = []
    while (
      i < lines.length &&
      lines[i].trim() !== '' &&
      !/^(#{1,4}\s+|>\s?|(-{3,}|\*{3,}|_{3,})$|\s*[-*•]\s+|\s*\d+[.)]\s+)/.test(lines[i].trim()) &&
      !(lines[i].includes('|') && i + 1 < lines.length && isTableSeparator(lines[i + 1]))
    ) {
      paraLines.push(lines[i])
      i++
    }
    out.push(
      <p key={`p-${key++}`} className="my-2 whitespace-pre-wrap break-words text-[15px] leading-7 text-neutral-100">
        {renderInlineFormatting(paraLines.join('\n'), citations, onSelectCitation)}
      </p>,
    )
  }

  return out
}

export const MarkdownRenderer: React.FC<MarkdownRendererProps> = ({
  content,
  citations = [],
  onSelectCitation,
  streaming = false,
}) => {
  const parts = content.split(/(```[^\n]*\r?\n[\s\S]*?```|```[\s\S]*?$)/g)

  return (
    <div className="space-y-1 break-words">
      {parts.map((part, idx) => {
        if (!part) return null
        if (part.startsWith('```')) {
          const closed = part.endsWith('```') && part.length > 6
          const inner = closed ? part.slice(3, -3) : part.slice(3)
          const newlineIdx = inner.search(/\r?\n/)
          const lang = newlineIdx >= 0 ? inner.slice(0, newlineIdx).trim() : ''
          const code = newlineIdx >= 0 ? inner.slice(newlineIdx).replace(/^\r?\n/, '') : inner
          return <CodeBlock key={`code-${idx}`} language={lang} code={code} />
        }
        return <React.Fragment key={`blk-${idx}`}>{renderMarkdownBlocks(part, citations, onSelectCitation)}</React.Fragment>
      })}
      {streaming && <span className="inline-block h-4 w-1.5 animate-pulse bg-amber-300 align-middle" />}
    </div>
  )
}

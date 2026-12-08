import { Fragment } from 'react'
import { Link } from 'react-router-dom'
import {
  parseInlineTokens,
  parseTableBlocksPreservingBr,
} from '../../utils/markdownParser'

const HEADING_SIZE_CLASSES = {
  sm: {
    1: 'text-sm font-bold text-white mt-2.5 mb-1',
    2: 'text-sm font-semibold text-white mt-2.5 mb-1',
    3: 'text-xs font-semibold uppercase tracking-wide text-cyan-200 mt-2 mb-1',
    4: 'text-xs font-semibold text-slate-100 mt-1.5 mb-0.5',
  },
  md: {
    1: 'text-lg font-bold text-white mt-3 mb-1.5',
    2: 'text-base font-bold text-white mt-3 mb-1.5',
    3: 'text-sm font-semibold text-cyan-200 mt-2.5 mb-1',
    4: 'text-sm font-semibold text-slate-100 mt-2 mb-1',
  },
}

const TEXT_ALIGN_CLASS = {
  left: 'text-start',
  center: 'text-center',
  right: 'text-end',
}

function renderInlineNodes(tokens, keyPrefix = 'in') {
  return tokens.map((tok, idx) => {
    const key = `${keyPrefix}-${idx}`
    switch (tok.type) {
      case 'text':
        return <Fragment key={key}>{tok.text}</Fragment>
      case 'linebreak':
        return <br key={key} />
      case 'code':
        return (
          <code
            key={key}
            className="rounded-md border border-white/10 bg-[#050816]/90 px-1.5 py-0.5 font-mono text-[0.85em] text-cyan-200"
          >
            {tok.text}
          </code>
        )
      case 'bold':
        return (
          <strong key={key} className="font-semibold text-white">
            {renderInlineNodes(tok.children, key)}
          </strong>
        )
      case 'italic':
        return (
          <em key={key} className="italic text-slate-100">
            {renderInlineNodes(tok.children, key)}
          </em>
        )
      case 'bolditalic':
        return (
          <strong key={key} className="font-semibold italic text-white">
            {renderInlineNodes(tok.children, key)}
          </strong>
        )
      case 'strike':
        return (
          <del key={key} className="text-slate-400 line-through">
            {renderInlineNodes(tok.children, key)}
          </del>
        )
      case 'link': {
        const inner = renderInlineNodes(tok.children, key)
        if (tok.href.startsWith('/') && !tok.href.startsWith('//')) {
          return (
            <Link
              key={key}
              to={tok.href}
              className="font-medium text-cyan-300 underline decoration-cyan-400/50 underline-offset-2 hover:text-cyan-200"
            >
              {inner}
            </Link>
          )
        }
        return (
          <a
            key={key}
            href={tok.href}
            target="_blank"
            rel="noopener noreferrer"
            className="font-medium text-cyan-300 underline decoration-cyan-400/50 underline-offset-2 hover:text-cyan-200"
          >
            {inner}
          </a>
        )
      }
      default:
        return null
    }
  })
}

function renderBlocks(blocks, { size = 'md', keyPrefix = 'blk' } = {}) {
  const headingScale = HEADING_SIZE_CLASSES[size] || HEADING_SIZE_CLASSES.md
  const textClass = size === 'sm' ? 'text-xs sm:text-[13px]' : 'text-sm'

  return blocks.map((block, idx) => {
    const key = `${keyPrefix}-${idx}`

    switch (block.type) {
      case 'heading': {
        const level = Math.min(4, Math.max(1, block.level || 2))
        const Tag = `h${level}`
        return (
          <Tag key={key} dir="auto" className={`${headingScale[level]} font-display`}>
            {renderInlineNodes(parseInlineTokens(block.text), key)}
          </Tag>
        )
      }

      case 'paragraph':
        return (
          <p key={key} dir="auto" className={`${textClass} leading-relaxed`}>
            {block.lines.map((line, lIdx) => (
              <Fragment key={`${key}-l-${lIdx}`}>
                {lIdx > 0 && <br />}
                {renderInlineNodes(parseInlineTokens(line), `${key}-l-${lIdx}`)}
              </Fragment>
            ))}
          </p>
        )

      case 'list': {
        const ListTag = block.ordered ? 'ol' : 'ul'
        const listStyleClass = block.ordered ? 'list-decimal' : 'list-disc'
        return (
          <ListTag
            key={key}
            start={block.ordered ? block.start : undefined}
            className={`${listStyleClass} space-y-1.5 ps-5 ${textClass} leading-relaxed`}
          >
            {block.items.map((itemText, itemIdx) => (
              <li key={`${key}-i-${itemIdx}`} dir="auto" className="ps-0.5">
                {renderInlineNodes(parseInlineTokens(itemText), `${key}-i-${itemIdx}`)}
              </li>
            ))}
          </ListTag>
        )
      }

      case 'blockquote':
        return (
          <blockquote
            key={key}
            dir="auto"
            className="space-y-1.5 border-s-2 border-cyan-400/60 bg-white/[0.03] py-1.5 ps-3.5 pe-2 text-slate-300 italic rounded-e-lg"
          >
            {renderBlocks(block.children, { size, keyPrefix: key })}
          </blockquote>
        )

      case 'codeblock':
        return (
          <pre
            key={key}
            dir="ltr"
            className="overflow-x-auto rounded-xl border border-white/10 bg-[#050816]/95 p-3 font-mono text-xs leading-relaxed text-cyan-200"
          >
            <code>{block.code}</code>
          </pre>
        )

      case 'hr':
        return <hr key={key} className="my-2 border-white/10" />

      case 'table':
        return (
          <div
            key={key}
            className="overflow-x-auto rounded-xl border border-white/12 bg-[#060A19]/90"
          >
            <table className="w-full min-w-[260px] border-collapse text-start text-xs">
              <thead className="bg-indigo-500/15 text-cyan-200">
                <tr>
                  {block.headers.map((header, hIdx) => {
                    const alignClass = TEXT_ALIGN_CLASS[block.alignments[hIdx]] || 'text-start'
                    return (
                      <th
                        key={`${key}-th-${hIdx}`}
                        dir="auto"
                        className={`border-b border-white/12 px-3 py-2 font-semibold ${alignClass}`}
                      >
                        {renderInlineNodes(parseInlineTokens(header), `${key}-th-${hIdx}`)}
                      </th>
                    )
                  })}
                </tr>
              </thead>
              <tbody className="divide-y divide-white/[0.07]">
                {block.rows.map((row, rIdx) => (
                  <tr
                    key={`${key}-r-${rIdx}`}
                    className={rIdx % 2 === 1 ? 'bg-white/[0.025]' : undefined}
                  >
                    {row.map((cell, cIdx) => {
                      const alignClass = TEXT_ALIGN_CLASS[block.alignments[cIdx]] || 'text-start'
                      return (
                        <td
                          key={`${key}-c-${rIdx}-${cIdx}`}
                          dir="auto"
                          className={`px-3 py-2 align-top text-slate-200 ${alignClass}`}
                        >
                          {renderInlineNodes(parseInlineTokens(cell), `${key}-c-${rIdx}-${cIdx}`)}
                        </td>
                      )
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )

      default:
        return null
    }
  })
}

export function FormattedContent({
  content,
  inline = false,
  size = 'md',
  className = '',
  dir = 'auto',
}) {
  if (content === null || content === undefined) return null
  const text = String(content)
  if (!text.trim()) return null

  if (inline) {
    const cleanInline = text.replace(/\r\n?/g, '\n').replace(/<br\s*\/?>/gi, ' ').replace(/\s*\n+\s*/g, ' ')
    return (
      <span dir={dir} className={className}>
        {renderInlineNodes(parseInlineTokens(cleanInline), 'inline')}
      </span>
    )
  }

  const blocks = parseTableBlocksPreservingBr(text)
  if (blocks.length === 0) return null

  return (
    <div dir={dir} className={`space-y-2.5 ${className}`.trim()}>
      {renderBlocks(blocks, { size })}
    </div>
  )
}

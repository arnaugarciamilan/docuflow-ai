import Markdown from 'react-markdown'
import remarkGfm from 'remark-gfm'

/**
 * Sin enlaces ni imágenes: la respuesta puede citar texto de documentos ajenos, y una
 * imagen remota bastaría para enviar datos fuera.
 */
const ALLOWED = [
  ...['p', 'strong', 'em', 'del', 'code', 'pre', 'ul', 'ol', 'li', 'br', 'hr', 'blockquote'],
  ...['h1', 'h2', 'h3', 'h4', 'table', 'thead', 'tbody', 'tr', 'th', 'td'],
]

export default function AgentMarkdown({ text }: { text: string }) {
  return (
    <div className="agent-answer">
      <Markdown remarkPlugins={[remarkGfm]} allowedElements={ALLOWED} unwrapDisallowed>
        {text}
      </Markdown>
    </div>
  )
}

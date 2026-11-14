# AI Elements in BrandStack

The conversation, message, suggestion, and model-selector components were copied
from the official AI Elements registry (`https://registry.ai-sdk.dev`) using
shadcn CLI 4.23.0 on 2026-11-14. AI Elements is copyright Vercel, Inc., licensed
under Apache-2.0. See `../../licenses/ai-elements.txt`.

BrandStack adaptations:

- `prompt-input.tsx` uses AI Elements' form/body/footer/tools/submit composition
  with controlled text, existing attachment processing, and existing SSE cancellation.
  It never resets or clears a draft independently of the feature's send lifecycle.
- Attachment removal stays visible and named on touch and keyboard, with 44px
  targets. File names are visible without hovering.
- Conversation scrolling uses the same scroll element as message pagination so
  prepending history preserves the reading anchor. Automatic scroll is instant,
  avoiding motion during streaming and reduced-motion use.
- Model selection uses the existing curated/OpenRouter catalog and pricing data,
  without remote provider logos or a new transport layer.

The shared `components/ui` controls are shadcn/ui source (MIT; see
`../../licenses/shadcn-ui.txt`). Radix primitives were selected to match the
official AI Elements component dependencies. The existing paper/green palette
is retained, including the legacy meaning of `text-muted`.

Beautiful UI design guidance: https://github.com/Kainiko943/beautiful-ui
AI Elements source: https://github.com/vercel/ai-elements
shadcn/ui source: https://github.com/shadcn-ui/ui

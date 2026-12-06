# Google Stitch Design Prompt — TracePilot Developer Documentation (`/docs`)

Design a modern, ultra-clean developer documentation portal for **TracePilot** (an OpenTelemetry observability and incident intelligence platform) matching the Precision Minimalism light design system (`#F5F7FA` soft neutral canvas, `#FFFFFF` elevated surfaces, `#F0F3F7` subtle containers, `#4257D6` restrained indigo primary accent, Inter UI typography, JetBrains Mono code blocks).

## Layout Architecture (Three Columns on Desktop)
1. **Left Sidebar (260px)**:
   - TracePilot logo + "Docs" badge
   - Compact expandable search bar with `Ctrl+K` / `Cmd+K` shortcut hint and subtle focus ring
   - Version selector (`v1.0`)
   - Categorized navigation: Getting Started, Integrations, OpenTelemetry, CLI, API Reference, Security
2. **Main Content Area (max-width 780px, generous whitespace)**:
   - Breadcrumbs + version pill
   - Clear page heading & concise summary
   - Numbered step-by-step setup blocks
   - Language tabs (Python, Node.js, Java, Go, .NET)
   - Crisp code blocks with header bar and one-click Copy button
   - Live OpenAPI 3.1 endpoint reference table
   - Previous / Next page navigation cards
3. **Right Sidebar (220px, sticky)**:
   - "On this page" section anchor links with active indicator
   - Subtle reading progress bar
   - Compact "Was this page helpful?" feedback widget

Visual style: Stripe Docs / Linear / Vercel Docs clarity, subtle 1px `#E2E8F0` borders, zero clutter, responsive mobile drawer navigation.

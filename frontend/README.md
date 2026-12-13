This is a [Next.js](https://nextjs.org) project bootstrapped with [`create-next-app`](https://nextjs.org/docs/app/api-reference/cli/create-next-app).

## Getting Started

First, run the development server:

```bash
npm run dev
# or
yarn dev
# or
pnpm dev
# or
bun dev
```

Open [http://localhost:3000](http://localhost:3000) with your browser to see the result.

You can start editing the page by modifying `app/page.tsx`. The page auto-updates as you edit the file.

This project uses [`next/font`](https://nextjs.org/docs/app/building-your-application/optimizing/fonts) to automatically optimize and load [Geist](https://vercel.com/font), a new font family for Vercel.

## Day and night themes

The app has a light (day) and a dark (night) theme. It follows the device setting until someone presses the sun/moon toggle. After that, the choice is saved in `localStorage` under `anvaya-theme`.

- **Colours are CSS variables.** `tailwind.config.ts` maps each colour to `rgb(var(--c-…) / <alpha-value>)`. `app/globals.css` sets the day values on `:root` and the night values on `.dark`. Because of this, ordinary classes switch theme without any `dark:` prefix. Their meanings:
  - `bg-white`: a card surface.
  - `bg-paper`: the page background.
  - `bg-panel` and `bg-panel-2`: soft fills.
  - `border-line`: a hairline border.
  - `text-ink`: main text.
  - The `zinc-*` scale and the 50–200 tints.
- **Fixed colours.** Lime (`brand-300`, `brand`, `brand-500`), saturated reds and ambers, and `text-white` look the same in both themes.
- **Always-dark pieces stay dark.** Dark cards and lime buttons keep their day colours inside them at night: `bg-ink`, `card-dark`, `btn-primary`, `btn-lime` and the call screens. To opt a dark area out by hand, add `theme-fixed`. To make an element inside such an area follow the theme, add `theme-follow`.
- **Charts and diagrams** read `--chart-*` and `--body-base`. React Flow gets `forceColorMode` from `useTheme()` in `lib/theme.tsx`.
- **No flash on load.** `THEME_SCRIPT` runs in `<head>` before the first paint. The switch itself is a circular reveal from the toggle, using the View Transitions API. If the browser lacks that API, or the user has reduced motion on, the theme swaps instantly.
- **Printing** always uses the day colours.

Before you merge a UI change, check it in both themes, at 390px and at 1440px.

## Learn More

To learn more about Next.js, take a look at the following resources:

- [Next.js Documentation](https://nextjs.org/docs) - learn about Next.js features and API.
- [Learn Next.js](https://nextjs.org/learn) - an interactive Next.js tutorial.

You can check out [the Next.js GitHub repository](https://github.com/vercel/next.js) - your feedback and contributions are welcome!

## Deploy on Vercel

The easiest way to deploy your Next.js app is to use the [Vercel Platform](https://vercel.com/new?utm_medium=default-template&filter=next.js&utm_source=create-next-app&utm_campaign=create-next-app-readme) from the creators of Next.js.

Check out our [Next.js deployment documentation](https://nextjs.org/docs/app/building-your-application/deploying) for more details.

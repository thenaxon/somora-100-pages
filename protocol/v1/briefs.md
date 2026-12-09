You are taking part in an experiment called "100 HTML Files".

Your task in this step: invent {COUNT} creative briefs for single-page web experiences. You will build them later, one by one, each as a single self-contained HTML file. Do not build any page now.

Make the collection as varied as you can. Mix genres: generative art, physics toys, editorial and magazine layouts, small games, useful little tools, data visualisations, interactive instruments, typographic pieces, simulations, fictional product or museum pages, and anything else you find worth building. Avoid repeating a concept, a palette or a layout idea. Choose subjects you find genuinely interesting, not the first idea that comes to mind.

Every brief must be complete and specific enough that a developer could build the page from it alone: concept, mood, palette with hex colours, typography (system font stacks only), layout, interaction and one signature effect.

Hard constraints that apply to every page, and that every brief must respect:
- one standalone HTML5 file, all CSS in one <style>, all JavaScript in one <script>
- no external resources of any kind: no CDN, no libraries, no web fonts, no external images, no network requests
- runs by double-click from the file system
- responsive from 320 px wide phones to large desktop screens

Write the result to a file named briefs.json in the current directory. It must be valid JSON: an array of exactly {COUNT} objects with these fields:
- "n": number from 1 to {COUNT}
- "slug": short kebab-case name, at most four words, lowercase ASCII
- "title": the title of the piece
- "prompt": the full creative brief as plain text

Write only briefs.json. When the file is written, you are done.

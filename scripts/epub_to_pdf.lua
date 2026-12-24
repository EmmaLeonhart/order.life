-- Used when the PDF is built from the EPUB (Emma, 2026-10-15: "the PDF would be built from the EPUB"):
-- pandoc reads the EPUB's hidden navigation (<nav> ... </nav>, the "landmarks" list) in as text, with links to
-- anchors that no longer exist. This drops it, so the PDF holds only the book.
--
-- It also lays the book out (Emma, 2026-10-19): "the PDF generation always has page breaks between the chapters",
-- and "each book, like all the 13 months, should have their own covers ... We'll just have blank cover things for
-- now", to become something more elaborate later, probably with AI art. So each month (a level-1 heading) starts on
-- a cover page of its own, with its art and its book's name (2026-10-20), and each chapter (level 2) starts a new page.
-- Emma, 2026-11-03: the images are fine as the books' covers, "but that's it": no chapter art, no portraits.
-- Emma, 2026-12-22, on the old Gaiad's pictures: "render them in the PDF" (Gaiad/pictures.tsv).
--   pandoc gaiad.epub -f epub --lua-filter scripts/epub_to_pdf.lua --toc --pdf-engine=typst -o gaiad.pdf

local function typst(text)
  return pandoc.RawBlock("typst", text)
end

local function esc(s)
  return (s:gsub("([\\#%[%]%*_`$<>@\"])", "\\%1"))
end

local function file_exists(path)
  local f = io.open(path, "rb")
  if f then f:close() return true end
  return false
end

local function cover(heading)
  -- The cover of one book: its art (static/covers/<month>.jpg, made with a local free model) above the month's name
  -- and the book's name ("Leo: The Book of Lehi").
  local month, book = heading:match("^(.-):%s*(.+)$")
  month = month or heading
  local art = "static/covers/" .. month:lower() .. ".jpg"
  local img = file_exists(art) and ('#image("/' .. art .. '", height: 60%)\n#v(1.5em)\n') or ""
  local sub = book and ("\n#v(0.5em)\n#text(size: 18pt, style: \"italic\")[" .. esc(book) .. "]") or ""
  return typst("#pagebreak(weak: true)\n#page(header: none, footer: none)[#align(center + horizon)[\n" .. img
               .. "#text(size: 36pt)[" .. esc(month) .. "]" .. sub .. "]]")
end


-- The EPUB reader wraps each month and chapter in a section Div, and Typst allows no page break or page inside a
-- container, so the section Divs are unwrapped first and the headings then stand at the top level.
local function flatten(blocks, out)
  for _, b in ipairs(blocks) do
    if b.t == "Div" and b.classes:includes("section") then
      flatten(b.content, out)
    else
      out[#out + 1] = b
    end
  end
  return out
end

-- A picture of Gaiad/pictures.tsv: a figure, or a paragraph holding nothing but one image (no caption).
local function verse_picture(b)
  if b.t == "Figure" then return true end
  if b.t ~= "Para" and b.t ~= "Plain" then return false end
  local images, other = 0, false
  for _, x in ipairs(b.content) do
    if x.t == "Image" then images = images + 1
    elseif x.t ~= "LineBreak" and x.t ~= "SoftBreak" and x.t ~= "Space" then other = true end
  end
  return images == 1 and not other
end

local function full_width(b)
  if b.t ~= "Figure" then b.content = b.content:filter(function(x) return x.t == "Image" end) end
  return b:walk({ Image = function(i) i.attributes = { width = "100%" } return i end })
end

function Pandoc(doc)
  -- Pictures beside the verse (Gaiad/PICTURES.md): the caption alone, in italics, without "Figure 1:".
  local out = { typst("#set figure(numbering: none)\n#show figure.caption: set text(style: \"italic\")") }
  local skipping, after_month = false, false
  for _, b in ipairs(flatten(doc.blocks, {})) do
    if b.t == "RawBlock" and b.format == "html" and b.text:match("^<nav") then
      skipping = true
    elseif skipping and b.t == "RawBlock" and b.format == "html" and b.text:match("^</nav>") then
      skipping = false
    elseif not skipping then
      if b.t == "Header" and b.level == 1 then
        out[#out + 1] = cover(pandoc.utils.stringify(b.content))
        out[#out + 1] = typst("#pagebreak(weak: true)")
        after_month = true
      elseif b.t == "Header" and b.level == 2 then
        -- The month's first chapter shares the page with the month's heading; every other chapter starts a page.
        if not after_month then
          out[#out + 1] = typst("#pagebreak(weak: true)")
        end
        after_month = false
      end
      if verse_picture(b) and out[#out].t == "RawBlock" and out[#out].text == "])]" then
        table.insert(out, #out, full_width(b))   -- a second picture of the same stanza goes under the first
      elseif verse_picture(b) and out[#out].t == "Para" then
        -- The stanza on the left, its picture on the right, kept together on one page.
        local stanza = table.remove(out)
        out[#out + 1] = typst("#block(breakable: false)[#grid(columns: (1fr, 38%), column-gutter: 1em, [")
        out[#out + 1] = stanza
        out[#out + 1] = typst("], [")
        out[#out + 1] = full_width(b)
        out[#out + 1] = typst("])]")
      else
        out[#out + 1] = b
      end
    end
  end
  doc.blocks = out
  return doc
end

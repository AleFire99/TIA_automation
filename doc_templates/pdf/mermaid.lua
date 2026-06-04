-- Pandoc Lua filter: render ```mermaid fenced blocks to PNG via mmdc.
-- Requires: npm install -g @mermaid-js/mermaid-cli (provides mmdc command)
-- Output PNGs cached in _mermaid_cache/ relative to cwd.

local mermaid_count = 0
local cache_dir = '_mermaid_cache'

local function is_windows()
  return package.config:sub(1, 1) == '\\'
end

local function ensure_dir(dir)
  if is_windows() then
    os.execute('if not exist "' .. dir .. '" mkdir "' .. dir .. '"')
  else
    os.execute('mkdir -p "' .. dir .. '"')
  end
end

local function shell_quote(s)
  if is_windows() then
    return '"' .. s .. '"'
  else
    return "'" .. s:gsub("'", "'\\''") .. "'"
  end
end

function CodeBlock(block)
  if not block.classes:includes('mermaid') then
    return nil
  end

  mermaid_count = mermaid_count + 1
  ensure_dir(cache_dir)

  local base = cache_dir .. '/diagram_' .. mermaid_count
  local infile  = base .. '.mmd'
  local outfile = base .. '.png'

  local f = io.open(infile, 'w')
  if not f then
    return pandoc.Para { pandoc.Str('[Mermaid error: cannot write ' .. infile .. ']') }
  end
  f:write(block.text)
  f:close()

  local cmd = 'mmdc -i ' .. shell_quote(infile)
           .. ' -o ' .. shell_quote(outfile)
           .. ' --scale 2 --quiet'
  local ok = os.execute(cmd)

  if ok == 0 or ok == true then
    -- default 65% width; override per block with ```mermaid {width="80%"}
    local pct = (block.attributes['width'] or '65%'):gsub('%%', '')
    local frac = tostring(tonumber(pct) / 100)
    local latex = '\\begin{center}\\includegraphics[width=' .. frac .. '\\linewidth]{'
               .. outfile .. '}\\end{center}'
    return pandoc.RawBlock('latex', latex)
  else
    return pandoc.Para { pandoc.Str('[Mermaid render failed — is mmdc installed?]') }
  end
end

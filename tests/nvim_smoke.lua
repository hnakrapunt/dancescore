-- Run from the repository with: mise exec -- nvim --headless -c 'luafile tests/nvim_smoke.lua'
local function smoke()
local root = vim.fn.getcwd()
local file = root .. '/build/editor-check.dance.yaml'
vim.fn.mkdir(root .. '/build', 'p')
vim.fn.writefile({
  'format: dancescore/0.1', 'title: Editor check', 'sequence:', '  - ',
}, file)
vim.cmd.edit(vim.fn.fnameescape(file))
assert(vim.fn.exists(':DanceBuild') == 2, 'DanceBuild command not loaded')
assert(vim.fn.exists(':DancePlay') == 2, 'DancePlay command not loaded')
assert(vim.wait(15000, function()
  local clients = vim.lsp.get_clients({ bufnr = 0, name = 'yamlls' })
  return #clients > 0 and clients[1].initialized
end, 100), 'yamlls did not initialize')
local client = vim.lsp.get_clients({ bufnr = 0, name = 'yamlls' })[1]
vim.wait(1000, function() return false end)
vim.fn.writefile({ vim.inspect(client.settings) }, root .. '/build/editor-settings.txt')
local response = client:request_sync('textDocument/completion', {
  textDocument = { uri = vim.uri_from_fname(file) }, position = { line = 3, character = 4 },
}, 10000, 0)
local result = response and response.result
local items = result and (result.items or result) or {}
local found = false
for _, item in ipairs(items) do if item.label:find('circle%-left') then found = true end end
assert(found, 'Missing figure identifier completion: ' .. vim.inspect(response))
vim.api.nvim_buf_set_lines(0, 3, -1, false, { '  - circle-left', '  - circle-right', 'tempo: fast' })
vim.cmd.write()
assert(vim.wait(10000, function()
  for _, diagnostic in ipairs(vim.diagnostic.get(0)) do
    if diagnostic.source == 'dancescore' and diagnostic.message:find('fast') then return true end
  end
  return false
end, 100), 'Missing compiler diagnostic for invalid tempo')
vim.fn.writefile({ vim.json.encode({ completion = true, completion_count = #items,
  diagnostics = vim.diagnostic.get(0), command = vim.fn.exists(':DanceBuild') == 2 }) }, root .. '/build/editor-result.json')
-- Parameter completion comes from the selected figure's schema, not a hardcoded list.
vim.api.nvim_buf_set_lines(0, 3, -1, false, { '  - circle-left:', '      ' })
vim.cmd.write()
vim.wait(300, function() return false end)
local parameters = client:request_sync('textDocument/completion', {
  textDocument = { uri = vim.uri_from_fname(file) }, position = { line = 4, character = 6 },
}, 10000, 0)
local parameter_items = parameters.result.items or parameters.result
local turns = false
for _, item in ipairs(parameter_items) do if item.label == 'turns' then turns = true end end
assert(turns, 'Missing figure parameter completion')
local hover = client:request_sync('textDocument/hover', {
  textDocument = { uri = vim.uri_from_fname(file) }, position = { line = 3, character = 8 },
}, 10000, 0)
assert(hover and hover.result and hover.result.contents, 'Missing figure hover documentation')
print('DanceScore: figure/parameter completion, hover, compiler diagnostics and commands verified')
end
local ok, err = pcall(smoke)
if not ok then print(err); vim.cmd('cquit 1') else vim.cmd('qa!') end

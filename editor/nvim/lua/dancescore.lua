-- Schema intelligence comes from yamlls. This module adds semantic diagnostics/build commands.
local M = {}
function M.setup(opts)
  opts = opts or {}
  local command = opts.command or { 'dancescore' }
  local namespace = vim.api.nvim_create_namespace('dancescore')
  if opts.schema then
    local function associate(client)
      if client and client.name == 'yamlls' then
        client.settings = vim.tbl_deep_extend('force', client.settings or {}, {
          yaml = { schemas = { [opts.schema] = { '**/*.dance.yaml', '**/*.dance.yml' } } },
        })
        client:notify('workspace/didChangeConfiguration', { settings = client.settings })
      end
    end
    vim.api.nvim_create_autocmd('LspAttach', {
      callback = function(event) associate(vim.lsp.get_client_by_id(event.data.client_id)) end,
    })
    for _, client in ipairs(vim.lsp.get_clients()) do associate(client) end
  end
  local jobs = {}
  local function run(buf, build)
    local filename = vim.api.nvim_buf_get_name(buf)
    if filename == '' then return end
    if vim.bo[buf].modified then
      vim.notify('Save the dance before checking or compiling it', vim.log.levels.WARN)
      return
    end
    if jobs[buf] then jobs[buf]:kill(15) end
    local args = vim.list_extend(vim.deepcopy(command), { build and 'compile' or 'check', filename })
    local tick = vim.api.nvim_buf_get_changedtick(buf)
    local job
    job = vim.system(args, { text = true, cwd = vim.fs.dirname(filename) }, vim.schedule_wrap(function(result)
      if jobs[buf] ~= job then return end
      jobs[buf] = nil
      if not vim.api.nvim_buf_is_valid(buf) or vim.api.nvim_buf_get_changedtick(buf) ~= tick then return end
      local diagnostics = {}
      for line in (result.stderr or ''):gmatch('[^\n]+') do
        local _, lnum, col, message = line:match('^(.-):(%d+):(%d+):%s*(.*)$')
        if lnum then
          table.insert(diagnostics, {
            lnum = tonumber(lnum) - 1, col = tonumber(col) - 1, message = message,
            severity = message:match('^warning:') and vim.diagnostic.severity.WARN or vim.diagnostic.severity.ERROR,
            source = 'dancescore',
          })
        end
      end
      if result.code ~= 0 and #diagnostics == 0 then
        table.insert(diagnostics, { lnum = 0, col = 0, message = result.stderr or 'DanceScore failed',
          severity = vim.diagnostic.severity.ERROR, source = 'dancescore' })
      end
      vim.diagnostic.set(namespace, buf, diagnostics)
      if build then
        vim.notify(vim.trim(result.code == 0 and result.stdout or result.stderr),
          result.code == 0 and vim.log.levels.INFO or vim.log.levels.ERROR)
      end
    end))
    jobs[buf] = job
  end
  local group = vim.api.nvim_create_augroup('DanceScore', { clear = true })
  vim.api.nvim_create_autocmd({ 'BufReadPost', 'BufWritePost' }, {
    group = group, pattern = { '**/*.dance.yaml', '**/*.dance.yml' }, callback = function(event) run(event.buf, false) end,
  })
  vim.api.nvim_create_autocmd('BufWipeout', { group = group, callback = function(event)
    if jobs[event.buf] then jobs[event.buf]:kill(15); jobs[event.buf] = nil end
  end })
  vim.api.nvim_create_user_command('DanceCheck', function() run(vim.api.nvim_get_current_buf(), false) end, {})
  vim.api.nvim_create_user_command('DanceBuild', function() run(vim.api.nvim_get_current_buf(), true) end, {})
  vim.api.nvim_create_user_command('DancePlay', function()
    local file = vim.api.nvim_buf_get_name(0)
    if file == '' or vim.bo.modified then
      vim.notify('Save the dance before opening the player', vim.log.levels.WARN)
      return
    end
    vim.cmd('botright 3new')
    vim.fn.jobstart(vim.list_extend(vim.deepcopy(command), { 'play', file }), { term = true })
    vim.cmd('wincmd p')
  end, {})
  vim.api.nvim_create_user_command('DanceSchema', function()
    local filename = vim.api.nvim_buf_get_name(0)
    local directory = vim.fs.dirname(filename)
    local destination = directory .. '/dancescore.schema.yaml'
    vim.system(vim.list_extend(vim.deepcopy(command), { 'schema', '--for', filename, '-o', destination }), { text = true },
      vim.schedule_wrap(function(result)
        if result.code == 0 then
          vim.notify('Wrote ' .. destination .. '; add # yaml-language-server: $schema=./dancescore.schema.yaml')
        else vim.notify(result.stderr, vim.log.levels.ERROR) end
      end))
  end, {})
end
return M

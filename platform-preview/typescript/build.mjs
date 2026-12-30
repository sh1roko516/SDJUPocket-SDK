/** Offline compiler. Reads TypeScript sources but never imports the plugin. */
import { spawnSync } from 'node:child_process'
import { copyFileSync, lstatSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { dirname, join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { parseArgs } from 'node:util'
import { build, transform } from 'esbuild'
import ts from 'typescript'

const root = dirname(fileURLToPath(import.meta.url))
const config = join(root, 'tsconfig.json')
const dist = resolve(root, '../../dist')
const python = process.env.PYTHON ?? (process.platform === 'win32' ? 'python' : 'python3')

function checkTypes(entry, signature) {
  const { options, errors } = ts.parseJsonConfigFileContent(
    JSON.parse(readFileSync(config, 'utf8')), ts.sys, root,
  )
  const sdk = join(root, signature === 'PageInvoke' ? 'src/page.ts' : 'src/index.ts')
  const program = ts.createProgram([entry, sdk], options)
  const diagnostics = [...errors, ...ts.getPreEmitDiagnostics(program)]
  if (diagnostics.length) {
    throw new Error(ts.formatDiagnostics(diagnostics, {
      getCanonicalFileName: name => name, getCurrentDirectory: () => root, getNewLine: () => '\n',
    }))
  }
  const file = program.getSourceFile(entry)
  const checker = program.getTypeChecker()
  const symbol = checker.getSymbolAtLocation(file)
  const fn = symbol && checker.getExportsOfModule(symbol).find(item => item.name === 'invoke')
  const api = checker.getSymbolAtLocation(program.getSourceFile(sdk))
  const contract = checker.getExportsOfModule(api).find(item => item.name === signature)
  const type = fn && checker.getTypeOfSymbolAtLocation(fn, file)
  if (!type?.getCallSignatures().length || !checker.isTypeAssignableTo(type, checker.getDeclaredTypeOfSymbol(contract))) {
    throw new Error(`main.ts 必须导出符合 ${signature} 的 invoke 函数`)
  }
}

async function compile(directory, options) {
  const manifest = join(directory, 'manifest.json')
  const entry = join(directory, 'main.ts')
  if (!lstatSync(manifest).isFile() || lstatSync(manifest).size > 65536 || !lstatSync(entry).isFile()) {
    throw new Error('请检查 main.ts、manifest.json 和清单大小')
  }
  const bytes = readFileSync(manifest)
  const { format, id } = JSON.parse(bytes.toString('utf8'))
  if (![4, 5, 6].includes(format)) throw new Error('TypeScript 插件要求格式 4、5 或 6')
  checkTypes(entry, format === 6 ? 'PageInvoke' : 'Invoke')
  const result = await build({
    entryPoints: [entry], bundle: true, write: false, format: 'esm', platform: 'neutral',
    target: 'es2020', minify: !options.readable, legalComments: 'none', charset: 'utf8',
    tsconfig: config, metafile: true, logLevel: 'silent',
  })
  const output = Object.values(result.metafile.outputs)
  if (output.length !== 1 || output[0].imports.length || !output[0].exports.includes('invoke')) {
    throw new Error('须生成单个无外部导入的 ES 模块，且导出 invoke')
  }

  // Validate the package before using its id as a path component.
  const stage = mkdtempSync(join(tmpdir(), 'sdplugin-'))
  try {
    const out = options['out-dir'] && resolve(options['out-dir'])
    writeFileSync(join(stage, 'manifest.json'), bytes)
    // A second formatting pass strips esbuild's per-module source path comments.
    const script = result.outputFiles[0]
    const formatted = options.readable
      ? (await transform(script.text, { charset: 'utf8', legalComments: 'none', target: 'es2020' })).code
      : script.contents
    writeFileSync(join(stage, 'main.js'), formatted)
    const args = ['-B', resolve(root, '../plugin.py'), 'build', stage, '--out-dir', out || join(dist, 'platform-preview')]
    const packed = spawnSync(python, args, { stdio: 'inherit' })
    if (packed.error) throw packed.error
    if (packed.status !== 0) throw new Error('插件清单或产物不符合要求')
    const folder = /^(con|prn|aux|nul|(?:com|lpt)[0-9])\./.test(id) ? '_' + id : id
    const destination = join(out || join(dist, 'typescript'), folder)
    mkdirSync(destination, { recursive: true })
    for (const file of ['main.js', 'manifest.json']) copyFileSync(join(stage, file), join(destination, file))
  } finally {
    rmSync(stage, { recursive: true, force: true })
  }
}

try {
  const { positionals: args, values } = parseArgs({
    allowPositionals: true, options: { readable: { type: 'boolean' }, 'out-dir': { type: 'string' } },
  })
  for (const dir of args.length ? args : ['examples/demo.library', 'examples/demo.planner', 'examples/demo.enrolments', 'examples/demo.checklist']) {
    await compile(resolve(dir), values)
  }
} catch (error) {
  console.error(error.message)
  process.exitCode = 1
}

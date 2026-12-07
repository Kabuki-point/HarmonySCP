// Run the pure ArkTS controllers with DevEco's bundled TypeScript; no npm install required.
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const ts = require(process.env.HARMONYSCP_TYPESCRIPT ||
  '/Applications/DevEco-Studio.app/Contents/tools/ohpm/node_modules/typescript/lib/typescript.js');

function createLoader(options = {}) {
  const cache = new Map();
  const stubs = options.stubs || {};
  function load(file) {
    const absolute = path.resolve(file);
    if (cache.has(absolute)) return cache.get(absolute).exports;
    const source = fs.readFileSync(absolute, 'utf8');
    const compiled = ts.transpileModule(source, {
      compilerOptions: { target: ts.ScriptTarget.ES2021, module: ts.ModuleKind.CommonJS }
    }).outputText;
    const result = { exports: {} };
    cache.set(absolute, result);
    function localRequire(specifier) {
      if (Object.prototype.hasOwnProperty.call(stubs, specifier)) return stubs[specifier];
      const target = path.resolve(path.dirname(absolute), specifier);
      if (Object.prototype.hasOwnProperty.call(stubs, target)) return stubs[target];
      if (specifier.startsWith('.')) {
        const candidates = [target, target + '.ets', target + '.ts', target + '.cjs'];
        const existing = candidates.find(candidate => fs.existsSync(candidate) && fs.statSync(candidate).isFile());
        if (existing) return load(existing);
      }
      return require(specifier);
    }
    const context = vm.createContext({
      console, setTimeout, clearTimeout, setInterval, clearInterval, Date, Promise, Error,
      ...(options.globals || {})
    });
    const execute = vm.runInContext('(function(require,module,exports){\n' + compiled + '\n})', context,
      { filename: absolute });
    execute(localRequire, result, result.exports);
    return result.exports;
  }
  return load;
}

module.exports = { createLoader };

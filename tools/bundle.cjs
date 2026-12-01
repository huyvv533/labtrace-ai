// Produce one portable HTML file for both file:// and GitHub Pages.
const fs = require('node:fs');
const path = require('node:path');
const root = path.resolve(__dirname, '..');
const read = p => fs.readFileSync(path.join(root, p), 'utf8').replace(/\r\n/g, '\n');
const stages = ['incident', 'resolution'].map(name =>
  JSON.parse(read('cases/esp32-bme280/' + name + '.json')));
const data = JSON.stringify(stages).replace(/</g, '\\u003c');
const html = read('viewer/index.html')
  .replace('/* STYLES */', () => read('viewer/style.css'))
  .replace('/* DATA */', () => 'const caseData = ' + data + ';')
  .replace('/* VIEWER */', () => read('.build/viewer.js'));
fs.mkdirSync(path.join(root, 'docs'), {recursive: true});
fs.writeFileSync(path.join(root, 'docs/index.html'), html);

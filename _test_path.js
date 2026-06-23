const path = require('path');
const ROOT = process.cwd();
const fileDir = '/战斗/战斗基础/战斗流程';
const linkPath = '../../标记与状态/战败标记/战斗-标记与状态-战败标记.md';

const absDir = path.join(ROOT, fileDir);
console.log('absDir:', absDir);

const resolved = path.resolve(absDir, linkPath);
console.log('resolved:', resolved);

let urlPath = path.relative(ROOT, resolved).replace(/\/g, '/').replace(/\.md$/, '');
console.log('urlPath:', urlPath);

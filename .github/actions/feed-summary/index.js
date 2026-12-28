// No packages: the runner's Node runs this file as it is.
const fs = require('fs');
const input = (name) => process.env[`INPUT_${name.toUpperCase()}`] || '';
const report = JSON.parse(fs.readFileSync(input('report'), 'utf8'));
if (report.valid + report.rejected !== report.lines) {
  console.log(`::error::${report.valid} + ${report.rejected} is not ${report.lines} lines`);
  process.exit(1);
}
const rupees = Number(report.valid_total).toLocaleString('en-US', { minimumFractionDigits: 2 });
const rows = [
  '| Lines | Accepted | Rejected | Accepted value |',
  '| --- | --- | --- | --- |',
  `| ${report.lines} | ${report.valid} | ${report.rejected} | Rs ${rupees} |`,
  '',
  `Tested: ${input('tested')}`,
];
fs.appendFileSync(process.env.GITHUB_STEP_SUMMARY, rows.join('\n') + '\n');
fs.appendFileSync(process.env.GITHUB_OUTPUT, `accepted=${report.valid_total}\n`);
console.log(rows.join('\n'));

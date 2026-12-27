/* Fixed Vietnamese words for tests about behaviour. The owner rewords the screens in
   dashboard/i18n/vi.json freely; a test that presses a button by its label asks for this file first,
   and reads sample_words_vi.json laid over the real dictionary. Keys and placeholders of the real
   file are checked by the i18n tests. */
'use strict';
const fs = require('node:fs');
const path = require('node:path');

const sample = JSON.parse(fs.readFileSync(path.join(__dirname, 'sample_words_vi.json'), 'utf8'));
const real = fs.readFileSync;
fs.readFileSync = function (file, ...rest) {
  const body = real.call(fs, file, ...rest);
  if (!/[\\/]i18n[\\/]vi\.json$/.test(String(file))) return body;
  const text = JSON.stringify({ ...JSON.parse(String(body)), ...sample }, null, 2);
  return Buffer.isBuffer(body) ? Buffer.from(text) : text;
};

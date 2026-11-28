import zlib from 'zlib';
import JSZip from 'jszip';

const MAX_EXTRACTED_CHARS = 22000;

function decodeXmlEntities(str: string): string {
  return str
    .replace(/&amp;/g, '&')
    .replace(/&lt;/g, '<')
    .replace(/&gt;/g, '>')
    .replace(/&quot;/g, '"')
    .replace(/&apos;/g, "'")
    .replace(/&#(\d+);/g, (_, num) => String.fromCharCode(Number(num)))
    .replace(/&#x([0-9a-fA-F]+);/g, (_, hex) => String.fromCharCode(parseInt(hex, 16)));
}

function decodeHexString(hex: string): string {
  const clean = hex.replace(/\s+/g, '');
  if (!clean) return '';
  const bytes: number[] = [];
  for (let i = 0; i < clean.length; i += 2) {
    const byte = parseInt(clean.slice(i, i + 2).padEnd(2, '0'), 16);
    if (!Number.isNaN(byte)) bytes.push(byte);
  }
  // Check for UTF-16BE BOM or high zero-byte ratio
  if (bytes.length >= 2 && bytes[0] === 0xfe && bytes[1] === 0xff) {
    let out = '';
    for (let i = 2; i + 1 < bytes.length; i += 2) {
      out += String.fromCharCode((bytes[i] << 8) | bytes[i + 1]);
    }
    return out;
  }
  const zeroEvenCount = bytes.filter((b, idx) => idx % 2 === 0 && b === 0).length;
  if (bytes.length >= 4 && zeroEvenCount >= Math.floor(bytes.length / 4)) {
    let out = '';
    for (let i = 0; i + 1 < bytes.length; i += 2) {
      const code = (bytes[i] << 8) | bytes[i + 1];
      if (code >= 32 || code === 9 || code === 10) out += String.fromCharCode(code);
    }
    if (out.trim()) return out;
  }
  return bytes
    .map((b) => (b >= 32 && b !== 127 ? String.fromCharCode(b) : b === 10 || b === 13 || b === 9 ? String.fromCharCode(b) : ''))
    .join('');
}

function hexCodePointToUnicode(hex: string): string {
  const clean = hex.replace(/\s+/g, '');
  if (!clean) return '';
  let out = '';
  for (let i = 0; i < clean.length; i += 4) {
    const chunk = clean.slice(i, i + 4);
    if (chunk.length === 4) {
      const cp = parseInt(chunk, 16);
      if (cp > 0) out += String.fromCharCode(cp);
    } else if (chunk.length === 2) {
      const cp = parseInt(chunk, 16);
      if (cp > 0) out += String.fromCharCode(cp);
    }
  }
  return out;
}

function buildToUnicodeMap(inflatedStrings: string[]): Map<string, string> {
  const cmap = new Map<string, string>();
  for (const content of inflatedStrings) {
    if (!content.includes('beginbfchar') && !content.includes('beginbfrange')) continue;

    // Parse beginbfchar ... endbfchar
    const bfcharBlocks = content.matchAll(/beginbfchar([\s\S]*?)endbfchar/g);
    for (const block of bfcharBlocks) {
      const pairs = block[1].matchAll(/<([0-9a-fA-F]+)>\s*<([0-9a-fA-F]+)>/g);
      for (const pair of pairs) {
        cmap.set(pair[1].toUpperCase(), hexCodePointToUnicode(pair[2]));
      }
    }

    // Parse beginbfrange ... endbfrange
    const bfrangeBlocks = content.matchAll(/beginbfrange([\s\S]*?)endbfrange/g);
    for (const block of bfrangeBlocks) {
      const ranges = block[1].matchAll(/<([0-9a-fA-F]+)>\s*<([0-9a-fA-F]+)>\s*<([0-9a-fA-F]+)>/g);
      for (const r of ranges) {
        const start = parseInt(r[1], 16);
        const end = parseInt(r[2], 16);
        let dst = parseInt(r[3], 16);
        const keyLen = r[1].length;
        if (end - start <= 512) {
          for (let code = start; code <= end; code++) {
            const keyHex = code.toString(16).toUpperCase().padStart(keyLen, '0');
            if (dst > 0) cmap.set(keyHex, String.fromCharCode(dst));
            dst += 1;
          }
        }
      }
    }
  }
  return cmap;
}

function decodeHexWithCMap(hex: string, cmap: Map<string, string>): string {
  const clean = hex.replace(/\s+/g, '').toUpperCase();
  if (!clean) return '';
  if (cmap.size > 0) {
    // Try 4-hex-digit keys first, then 2-hex-digit keys
    if (clean.length % 4 === 0) {
      let out = '';
      let hits = 0;
      for (let i = 0; i < clean.length; i += 4) {
        const k = clean.slice(i, i + 4);
        const mapped = cmap.get(k);
        if (mapped) {
          out += mapped;
          hits++;
        } else {
          out += decodeHexString(k);
        }
      }
      if (hits > 0) return out;
    }
    if (clean.length % 2 === 0) {
      let out = '';
      let hits = 0;
      for (let i = 0; i < clean.length; i += 2) {
        const k = clean.slice(i, i + 2);
        const mapped = cmap.get(k);
        if (mapped) {
          out += mapped;
          hits++;
        } else {
          out += decodeHexString(k);
        }
      }
      if (hits > 0) return out;
    }
  }
  return decodeHexString(clean);
}

function decodePdfLiteralString(raw: string): string {
  let out = '';
  for (let i = 0; i < raw.length; i++) {
    const ch = raw[i];
    if (ch !== '\\') {
      out += ch;
      continue;
    }
    i++;
    if (i >= raw.length) break;
    const esc = raw[i];
    if (esc === 'n') out += '\n';
    else if (esc === 'r') out += '\r';
    else if (esc === 't') out += '\t';
    else if (esc === 'b' || esc === 'f') out += ' ';
    else if (esc === '(' || esc === ')' || esc === '\\') out += esc;
    else if (esc === '\r' || esc === '\n') {
      // Escaped newline continuation
    } else if (esc >= '0' && esc <= '7') {
      let oct = esc;
      for (let k = 0; k < 2 && i + 1 < raw.length && raw[i + 1] >= '0' && raw[i + 1] <= '7'; k++) {
        oct += raw[++i];
      }
      const code = parseInt(oct, 8);
      if (code >= 32) out += String.fromCharCode(code);
    } else {
      out += esc;
    }
  }
  return out;
}

function extractTextFromPdfContentStream(streamText: string, cmap: Map<string, string>): string {
  const chunks: string[] = [];
  const btBlocks = streamText.matchAll(/BT([\s\S]*?)ET/g);

  for (const block of btBlocks) {
    const body = block[1];
    let i = 0;
    const blockParts: string[] = [];

    while (i < body.length) {
      const ch = body[i];

      // Literal string (...)
      if (ch === '(') {
        i++;
        let depth = 1;
        let raw = '';
        while (i < body.length && depth > 0) {
          const c = body[i];
          if (c === '\\') {
            raw += c;
            if (i + 1 < body.length) raw += body[++i];
          } else if (c === '(') {
            depth++;
            raw += c;
          } else if (c === ')') {
            depth--;
            if (depth > 0) raw += c;
          } else {
            raw += c;
          }
          i++;
        }
        const decoded = decodePdfLiteralString(raw);
        if (decoded) blockParts.push(decoded);
        continue;
      }

      // Hex string <...> (not dictionary << >>)
      if (ch === '<' && body[i + 1] !== '<') {
        const endIdx = body.indexOf('>', i + 1);
        if (endIdx > i) {
          const hex = body.slice(i + 1, endIdx);
          const decoded = decodeHexWithCMap(hex, cmap);
          if (decoded) blockParts.push(decoded);
          i = endIdx + 1;
          continue;
        }
      }

      // Line positioning operators -> add spacing / newline hints
      if ((ch === 'T' && (body[i + 1] === 'd' || body[i + 1] === 'D' || body[i + 1] === '*')) || ch === "'" || ch === '"') {
        const prev = blockParts[blockParts.length - 1] || '';
        if (prev && !prev.endsWith('\n') && !prev.endsWith(' ')) {
          blockParts.push(body[i + 1] === '*' || ch === "'" ? '\n' : ' ');
        }
        i += ch === 'T' ? 2 : 1;
        continue;
      }

      // Negative kerning numbers inside [...] TJ -> word space when gap <= -140
      if (ch === '-' && /\d/.test(body[i + 1] || '')) {
        let numStr = '-';
        i++;
        while (i < body.length && /[\d.]/.test(body[i])) {
          numStr += body[i++];
        }
        if (Number(numStr) <= -140) {
          const prev = blockParts[blockParts.length - 1] || '';
          if (prev && !prev.endsWith(' ') && !prev.endsWith('\n')) {
            blockParts.push(' ');
          }
        }
        continue;
      }

      i++;
    }

    const joined = blockParts.join('').replace(/[ \t]+/g, ' ').trim();
    if (joined) chunks.push(joined);
  }

  return chunks.join('\n');
}

export function extractPdfText(buffer: Buffer): string {
  const rawLatin1 = buffer.toString('latin1');
  const inflatedStreams: string[] = [];

  // Extract all stream ... endstream sections
  const streamRegex = /stream(?:\r\n|\n|\r)([\s\S]*?)(?:\r\n|\n|\r)?endstream/g;
  let match: RegExpExecArray | null;
  while ((match = streamRegex.exec(rawLatin1)) !== null) {
    const streamRaw = match[1];
    const streamBuf = Buffer.from(streamRaw, 'latin1');
    let decoded = '';

    try {
      decoded = zlib.inflateSync(streamBuf).toString('latin1');
    } catch {
      try {
        decoded = zlib.inflateRawSync(streamBuf).toString('latin1');
      } catch {
        // Fallback: might be uncompressed PDF content stream
        decoded = streamRaw;
      }
    }

    if (decoded) {
      inflatedStreams.push(decoded);
    }
  }

  // Fallback if no streams matched
  if (inflatedStreams.length === 0) {
    inflatedStreams.push(rawLatin1);
  }

  const cmap = buildToUnicodeMap(inflatedStreams);
  const extractedParts: string[] = [];

  for (const s of inflatedStreams) {
    if (s.includes('BT') && s.includes('ET')) {
      const txt = extractTextFromPdfContentStream(s, cmap);
      if (txt.trim()) extractedParts.push(txt.trim());
    }
  }

  let combined = extractedParts
    .join('\n\n')
    .replace(/\r\n/g, '\n')
    .replace(/\n{3,}/g, '\n\n')
    .trim();

  if (!combined) {
    return '[PDF contained no extractable embedded text — it may be a scanned image PDF or use unsupported custom font compression.]';
  }

  if (combined.length > MAX_EXTRACTED_CHARS) {
    combined = `${combined.slice(0, MAX_EXTRACTED_CHARS)}\n\n... [Truncated at ${MAX_EXTRACTED_CHARS.toLocaleString()} characters]`;
  }

  return combined;
}

export async function extractOfficeOrTextDocument(
  buffer: Buffer,
  fileName: string,
  mimeType: string
): Promise<{ extLabel: string; extractedText: string; isImage: boolean }> {
  const ext = (fileName.split('.').pop() || '').toLowerCase();
  const extLabel = (ext || mimeType.split('/').pop() || 'FILE').toUpperCase();

  // Image files
  if (mimeType.startsWith('image/') || ['png', 'jpg', 'jpeg', 'webp', 'gif', 'svg'].includes(ext)) {
    if (ext === 'svg') {
      return {
        extLabel: 'SVG',
        extractedText: buffer.toString('utf-8').slice(0, MAX_EXTRACTED_CHARS),
        isImage: true,
      };
    }
    return {
      extLabel,
      extractedText: `[Attached image file: ${fileName} (${extLabel}, ${(buffer.length / 1024).toFixed(1)} KB)]`,
      isImage: true,
    };
  }

  // PDF files
  if (ext === 'pdf' || mimeType === 'application/pdf') {
    return {
      extLabel: 'PDF',
      extractedText: extractPdfText(buffer),
      isImage: false,
    };
  }

  // DOCX / PPTX / XLSX via JSZip
  if (ext === 'docx') {
    try {
      const zip = await JSZip.loadAsync(buffer);
      const xmlFiles = Object.keys(zip.files)
        .filter((name) => /^word\/(document|header\d+|footer\d+)\.xml$/.test(name))
        .sort();
      const texts: string[] = [];
      for (const xf of xmlFiles) {
        const xml = await zip.files[xf].async('string');
        const cleaned = decodeXmlEntities(
          xml
            .replace(/<\/w:p>/g, '\n')
            .replace(/<\/w:tc>/g, ' | ')
            .replace(/<w:tab\/>/g, '\t')
            .replace(/<[^>]+>/g, '')
        )
          .replace(/\n{3,}/g, '\n\n')
          .trim();
        if (cleaned) texts.push(cleaned);
      }
      const result = texts.join('\n\n').slice(0, MAX_EXTRACTED_CHARS);
      return {
        extLabel: 'DOCX',
        extractedText: result || '[Empty DOCX document]',
        isImage: false,
      };
    } catch {
      return {
        extLabel: 'DOCX',
        extractedText: '[Failed to extract text from DOCX file]',
        isImage: false,
      };
    }
  }

  if (ext === 'pptx') {
    try {
      const zip = await JSZip.loadAsync(buffer);
      const slideFiles = Object.keys(zip.files)
        .filter((name) => /^ppt\/slides\/slide\d+\.xml$/.test(name))
        .sort((a, b) => {
          const na = parseInt(a.match(/\d+/)?.[0] || '0', 10);
          const nb = parseInt(b.match(/\d+/)?.[0] || '0', 10);
          return na - nb;
        });
      const slides: string[] = [];
      for (const sf of slideFiles) {
        const xml = await zip.files[sf].async('string');
        const cleaned = decodeXmlEntities(
          xml
            .replace(/<\/a:p>/g, '\n')
            .replace(/<[^>]+>/g, ' ')
        )
          .replace(/[ \t]+/g, ' ')
          .replace(/\n{2,}/g, '\n')
          .trim();
        if (cleaned) slides.push(`[Slide ${sf.match(/\d+/)?.[0]}]\n${cleaned}`);
      }
      return {
        extLabel: 'PPTX',
        extractedText: slides.join('\n\n').slice(0, MAX_EXTRACTED_CHARS) || '[Empty PPTX presentation]',
        isImage: false,
      };
    } catch {
      return {
        extLabel: 'PPTX',
        extractedText: '[Failed to extract text from PPTX file]',
        isImage: false,
      };
    }
  }

  if (ext === 'xlsx') {
    try {
      const zip = await JSZip.loadAsync(buffer);
      const sharedXml = zip.files['xl/sharedStrings.xml']
        ? await zip.files['xl/sharedStrings.xml'].async('string')
        : '';
      const cleaned = decodeXmlEntities(
        sharedXml
          .replace(/<\/si>/g, '\n')
          .replace(/<[^>]+>/g, ' ')
      )
        .replace(/[ \t]+/g, ' ')
        .trim()
        .slice(0, MAX_EXTRACTED_CHARS);
      return {
        extLabel: 'XLSX',
        extractedText: cleaned || '[No text cells extracted from XLSX]',
        isImage: false,
      };
    } catch {
      return {
        extLabel: 'XLSX',
        extractedText: '[Failed to extract text from XLSX file]',
        isImage: false,
      };
    }
  }

  // Fallback for all plain-text / code / structured documents
  const text = buffer.toString('utf-8').replace(/\0/g, '').trim();
  const truncated =
    text.length > MAX_EXTRACTED_CHARS
      ? `${text.slice(0, MAX_EXTRACTED_CHARS)}\n\n... [Truncated at ${MAX_EXTRACTED_CHARS.toLocaleString()} characters]`
      : text;

  return {
    extLabel,
    extractedText: truncated || `[Empty file: ${fileName}]`,
    isImage: false,
  };
}

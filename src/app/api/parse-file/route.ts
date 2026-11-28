import { NextRequest, NextResponse } from 'next/server';
import { extractOfficeOrTextDocument } from '@/lib/parseDocument';

export const dynamic = 'force-dynamic';
export const maxDuration = 30;

export async function POST(req: NextRequest) {
  try {
    const formData = await req.formData();
    const file = formData.get('file');

    if (!file || !(file instanceof File)) {
      return NextResponse.json({ error: 'No file uploaded' }, { status: 400 });
    }

    const arrayBuf = await file.arrayBuffer();
    const buffer = Buffer.from(arrayBuf);
    const parsed = await extractOfficeOrTextDocument(buffer, file.name, file.type || '');

    return NextResponse.json({
      success: true,
      name: file.name,
      sizeBytes: file.size,
      extLabel: parsed.extLabel,
      extractedText: parsed.extractedText,
      isImage: parsed.isImage,
      charCount: parsed.extractedText.length,
    });
  } catch (err: unknown) {
    const msg = err instanceof Error ? err.message : 'Failed to parse document';
    return NextResponse.json({ success: false, error: msg }, { status: 500 });
  }
}

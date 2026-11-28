'use client';

import React, { useState, useEffect } from 'react';
import { Sparkles } from 'lucide-react';

export type ModelBrandKey =
  | 'openai'
  | 'claude'
  | 'qwen'
  | 'meta'
  | 'gemma'
  | 'mistral'
  | 'deepseek'
  | 'groq';

export interface ModelBrandMeta {
  brand: ModelBrandKey;
  label: string;
  iconUrl: string;
  ringColor: string;
}

const LOBEHUB_CDN = 'https://cdn.jsdelivr.net/npm/@lobehub/icons-static-svg@latest/icons';

export function resolveModelBrand(modelId: string, provider?: string): ModelBrandMeta {
  const id = (modelId || '').toLowerCase();
  const prov = (provider || '').toLowerCase();

  if (
    id.includes('gpt') ||
    id.includes('openai') ||
    id.includes('chatgpt') ||
    /^o[134](-|$)/.test(id) ||
    prov === 'openai'
  ) {
    return {
      brand: 'openai',
      label: 'OpenAI / ChatGPT',
      iconUrl: `${LOBEHUB_CDN}/openai.svg`,
      ringColor: '#A14645',
    };
  }

  if (id.includes('claude') || id.includes('anthropic') || prov === 'anthropic') {
    return {
      brand: 'claude',
      label: 'Anthropic Claude',
      iconUrl: `${LOBEHUB_CDN}/claude.svg`,
      ringColor: '#D97706',
    };
  }

  if (id.includes('qwen')) {
    return {
      brand: 'qwen',
      label: 'Qwen',
      iconUrl: `${LOBEHUB_CDN}/qwen.svg`,
      ringColor: '#6366F1',
    };
  }

  if (id.includes('llama') || id.includes('meta')) {
    return {
      brand: 'meta',
      label: 'Meta Llama',
      iconUrl: `${LOBEHUB_CDN}/meta.svg`,
      ringColor: '#0668E1',
    };
  }

  if (id.includes('gemma') || id.includes('gemini') || id.includes('google')) {
    return {
      brand: 'gemma',
      label: 'Google Gemma',
      iconUrl: `${LOBEHUB_CDN}/gemma.svg`,
      ringColor: '#4285F4',
    };
  }

  if (id.includes('mistral') || id.includes('mixtral')) {
    return {
      brand: 'mistral',
      label: 'Mistral AI',
      iconUrl: `${LOBEHUB_CDN}/mistral.svg`,
      ringColor: '#F97316',
    };
  }

  if (id.includes('deepseek')) {
    return {
      brand: 'deepseek',
      label: 'DeepSeek',
      iconUrl: `${LOBEHUB_CDN}/deepseek.svg`,
      ringColor: '#3B82F6',
    };
  }

  return {
    brand: 'groq',
    label: 'Groq Cloud',
    iconUrl: `${LOBEHUB_CDN}/groq.svg`,
    ringColor: '#F55036',
  };
}

interface ModelBrandIconProps {
  modelId: string;
  provider?: string;
  size?: number;
  isLight?: boolean;
  className?: string;
}

export default function ModelBrandIcon({
  modelId,
  provider,
  size = 16,
  isLight = false,
  className = '',
}: ModelBrandIconProps) {
  const meta = resolveModelBrand(modelId, provider);
  const [imgFailed, setImgFailed] = useState(false);

  useEffect(() => {
    setImgFailed(false);
  }, [meta.iconUrl]);

  if (imgFailed) {
    if (meta.brand === 'openai') {
      return (
        <svg
          width={size}
          height={size}
          viewBox="0 0 24 24"
          fill="none"
          stroke={isLight ? '#0F172A' : '#ECEAE6'}
          strokeWidth="1.75"
          strokeLinecap="round"
          strokeLinejoin="round"
          className={className}
        >
          <circle cx="12" cy="12" r="9" />
          <path d="M8.5 9.5L12 7.5l3.5 2v5L12 16.5l-3.5-2v-5z" />
        </svg>
      );
    }
    return <Sparkles style={{ width: size, height: size, color: meta.ringColor }} className={className} />;
  }

  return (
    <img
      src={meta.iconUrl}
      alt={meta.label}
      width={size}
      height={size}
      onError={() => setImgFailed(true)}
      className={`object-contain shrink-0 ${isLight ? '' : 'brightness-0 invert'} ${className}`}
      style={{ width: size, height: size }}
    />
  );
}

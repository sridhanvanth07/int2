export type OCRLanguage = 'en' | 'ta' | 'hi'

export interface DocumentPageMetadata {
  page_number: number
  source_width: number
  source_height: number
  source_unit: 'points' | 'pixels'
  rendered_width_pixels?: number | null
  rendered_height_pixels?: number | null
  rendered_format?: 'png' | null
}

export interface DocumentSession {
  document_id: string
  session_id: string
  document_type: 'image' | 'pdf'
  file_format: 'jpg' | 'jpeg' | 'png' | 'pdf'
  file_size_bytes: number
  page_count: number
  pdf_metadata_available?: boolean | null
  processing_status: 'processing' | 'ready'
  pages: DocumentPageMetadata[]
  created_at: string
  expires_at: string
}

export interface ReviewEvidenceReference {
  region_id: string
  page_number: number
}

export interface ReviewField {
  field_id: string
  semantic_key: string
  original_label: string | null
  original_value: string | null
  current_value: string | null
  value_origin: 'extraction' | 'customer_correction'
  corrected: boolean
  missing_value: boolean
  reviewed: boolean
  extraction_status: 'extracted' | 'ambiguous' | 'uncertain'
  evidence_status: 'supported' | 'insufficient' | 'ambiguous'
  source_region_ids: string[]
  evidence_references: ReviewEvidenceReference[]
  candidates: string[]
  ambiguity: string | null
  evidence_issues: string[]
}

export interface ReviewState {
  session_id: string
  document_id: string
  extraction_status: 'complete' | 'partial' | 'no_information' | 'empty'
  fields: ReviewField[]
  ambiguities: string[]
  confirmed: boolean
  created_at: string
  updated_at: string
  confirmed_at: string | null
}

export interface ApiErrorEnvelope {
  error: { code: string; message: string }
}

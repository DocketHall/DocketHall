/*
 * Copyright 2026 Ryan Hankins
 *
 * This program is free software: you can redistribute it and/or modify
 * it under the terms of the GNU Affero General Public License as
 * published by the Free Software Foundation, either version 3 of the
 * License, or (at your option) any later version.
 *
 * This program is distributed in the hope that it will be useful,
 * but WITHOUT ANY WARRANTY; without even the implied warranty of
 * MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
 * GNU Affero General Public License for more details.
 *
 * You should have received a copy of the GNU Affero General Public License
 * along with this program.  If not, see <https://www.gnu.org/licenses/>.
 */

/** What the City Code routes send. See api/app/modules/codification/models.py and schema.py. */

export type NodeType = 'article' | 'division' | 'series' | 'section';

export interface CodeSection {
  id: number;
  chapter_id: number;
  parent_id: number | null;
  node_type: NodeType;
  section_number: string;
  article: string;
  title: string;
  summary: string;
  body: string;
  ordinance_ref: string;
  effective_date: string;
  source_pdf_url: string;
  has_uploaded_pdf: boolean;
  sort_order: number;
  is_published: boolean;
  updated_at: string;
  parent_pdf_section_id: number | null;
  descendant_count: number;
  children: CodeSection[];
  /** Only there for a search. */
  matched?: boolean | null;
}

export interface CodeChapter {
  id: number;
  code_prefix: string;
  title: string;
  description: string;
  sort_order: number;
  is_published: boolean;
  sections: CodeSection[];
}

/** What a section needs to know of its chapter. */
export type ChapterRef = Pick<CodeChapter, 'id' | 'code_prefix' | 'title'>;

export interface SectionAncestor {
  id: number;
  section_number: string;
  title: string;
  node_type: NodeType;
}

/** A section with its chapter, and the sections above it when it came from flattenTreeSections. */
export interface TreeSection extends CodeSection {
  chapter_prefix: string;
  chapter_title: string;
  ancestors?: SectionAncestor[];
}

/** What the reader needs to open a section. */
export interface SectionTarget {
  id: number;
  chapter_id: number;
  chapter_prefix: string;
  chapter_title?: string;
  section_number: string;
  ancestors?: SectionAncestor[];
}

export type OpenSection = (section: SectionTarget, anchorId?: string | null) => void;
export type CopySectionLink = (sectionNumber: string, anchorId?: string) => void;
export type ViewMode = 'overview' | 'chapter' | 'section' | 'search';

/** What the chapter and section pages share. */
export interface ReadingProps {
  allSectionsMap: Map<string, TreeSection>;
  q: string;
  copiedKey: string;
  copySectionLink: CopySectionLink;
  openSection: OpenSection;
  companionIds: Set<number>;
}

export interface PageHeadingProps {
  ReaderHeading: 'h1' | 'h2';
  headingRef: import('react').Ref<HTMLHeadingElement>;
}

/** A heading inside a section's text, as the contents list it. */
export interface SubsectionEntry {
  id: string;
  number: string;
  label: string;
}

export interface ArticleBlock { type: 'article'; label: string; raw: string }
export interface SubsectionBlock {
  type: 'subsection';
  id: string;
  number: string;
  heading: string;
  readableHeading: string;
  text: string;
}
export interface ClauseBlock { type: 'clause'; level: number; marker: string; text: string }
export interface ImageBlock { type: 'image'; alt: string; url: string; caption: string }
export interface TableBlock { type: 'table'; headers: string[]; rows: string[][]; caption?: string }
export interface TextBlock { type: 'history' | 'ordaining' | 'paragraph'; text: string }
export type CodeBlock = ArticleBlock | SubsectionBlock | ClauseBlock | ImageBlock | TableBlock | TextBlock;

/** What the text of a section needs to link its cross-references and mark a search. */
export interface CrossRefProps {
  sectionMap?: Map<string, TreeSection>;
  currentSectionId?: number;
  onSelectSection?: (section: TreeSection, anchorId?: string | null) => void;
  query?: string;
}

/** Something an import or bulk action could not do. */
export interface ImportFailure {
  /** A section: its id and number. A file: its name, and its address if it was fetched. */
  id?: number;
  section_number?: string;
  filename?: string;
  url?: string;
  error: string;
}

/** The counts of one or more linked-PDF imports, added together. */
export interface SyncResult {
  imported: number;
  children_created: number;
  children_updated: number;
  ocr_used_count: number;
  reformatted: number;
  skipped: number;
  failed: ImportFailure[];
  warnings: string[];
}

/** What one request to POST /api/codification/import-linked-pdfs answers. */
export interface SyncPage extends SyncResult {
  total: number;
  next_offset: number | null;
}

export interface CodeRevision {
  id: number;
  ordinance_number: string;
  effective_date: string;
  change_summary: string;
  previous_body: string;
  new_body: string;
  edited_by: string;
  created_at: string;
}

/** A section as the editor's form holds it and sends it. */
export interface SectionValues {
  section_number: string;
  article: string;
  title: string;
  ordinance_ref: string;
  effective_date: string;
  summary: string;
  body: string;
  source_pdf_url: string;
  is_published: boolean;
}

export type BulkAction = 'publish' | 'unpublish' | 'split' | 'reformat' | 'reextract' | 'move_chapter' | 'delete';

/** The fields of a chapter that its edit dialog changes. */
export type EditingChapter = Pick<CodeChapter, 'id' | 'code_prefix' | 'title'>;

/** What the chapter tables of the admin page read and change. */
export interface AdminView {
  search: string;
  loadCode: () => Promise<unknown>;
  openSection: (sectionId: number) => void;
  expandedChapters: Record<number, boolean>;
  setExpandedChapters: import('react').Dispatch<import('react').SetStateAction<Record<number, boolean>>>;
  expandedAdminRows: Record<number, boolean>;
  setExpandedAdminRows: import('react').Dispatch<import('react').SetStateAction<Record<number, boolean>>>;
  selectedIds: Set<number>;
  toggleSelectId: (sectionId: number) => void;
}

/** A section as an import preview shows it. See api/app/modules/codification/import_reading.py. */
export interface PreviewNode {
  section_number: string;
  node_type: NodeType;
  article: string;
  title: string;
  summary: string;
  body: string;
  ordinance_ref: string;
  effective_date: string;
  subsection_count: number;
  body_length: number;
  body_preview: string;
  source_filename: string;
  source_pdf_url?: string;
  source_ref?: string;
  text_incomplete?: boolean;
  children: PreviewNode[];
  /** Which upload the section came in; added here and not sent back. */
  _batch?: number;
}

export interface PreviewChapter {
  code_prefix: string;
  title: string;
  sections: PreviewNode[];
}

export interface ImportPreview {
  mode: 'preview';
  files_processed: number;
  total_sections: number;
  total_nodes: number;
  ocr_files: number;
  ocr_pages: number;
  chapters: PreviewChapter[];
  warnings: string[];
  failed: ImportFailure[];
}

/** What saving one or more imports did, added together. */
export interface ImportSummary {
  files_processed: number;
  chapters_created: number;
  sections_created: number;
  sections_updated: number;
  sections_skipped: number;
  published_skipped: number;
  children_created: number;
  children_updated: number;
  ocr_files: number;
  warnings: string[];
  failed: ImportFailure[];
}

/** A PDF link found on a web page or in a list. */
export interface DiscoveredUrl {
  url: string;
  filename: string;
  link_text: string;
  chapter_prefix: string;
  section_number: string;
  title: string;
}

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

// The files each picker offers. The server decides (api/app/storage/file_types.py), and says what it takes.
// tests/rules/test_upload_rules.py compares the two lists.
export const UPLOAD_TYPES = {
  addressProof: '.pdf,.jpg,.jpeg,.png,.webp,.heic',
  agendaFile: '.pdf,.docx,.xlsx,.pptx,.csv,.png,.jpg,.jpeg,.txt,.md',
  backup: '.zip,.enc',
  captions: '.vtt',
  cityPicture: '.png,.jpg,.jpeg,.webp,.gif,.bmp,.tif,.tiff',
  codeImport: '.pdf,.zip',
  // For residents: private details cannot be removed from .doc, .xls and .heic files.
  complaintEvidence: '.pdf,.png,.jpg,.jpeg,.webp,.gif,.docx,.xlsx,.csv,.txt',
  complaintFile: '.pdf,.png,.jpg,.jpeg,.webp,.gif,.heic,.doc,.docx,.xls,.xlsx,.csv,.txt',
  contractorInsurance: '.pdf,.png,.jpg,.jpeg',
  csv: '.csv',
  // Lets a phone open its camera.
  fieldPhoto: 'image/*',
  map: '.geojson,.json',
  noticeFile: '.pdf,.png,.jpg,.jpeg,.webp,.doc,.docx,.xls,.xlsx,.csv,.txt',
  pdf: '.pdf',
  permitDocument: '.pdf,.png,.jpg,.jpeg,.webp,.gif,.heic,.doc,.docx,.xls,.xlsx,.csv,.txt,.dwg,.dxf',
  recordFile: '.pdf,.png,.jpg,.jpeg,.webp,.gif,.heic,.doc,.docx,.xls,.xlsx,.csv,.txt,.zip',
  spotApplication: '.pdf,.jpg,.jpeg,.png,.webp,.heic',
  webPicture: '.png,.jpg,.jpeg,.webp,.gif',
  // A phone sends .jpg when .heic is not offered.
  workOrderPhoto: '.jpg,.jpeg,.png,.webp',
};

import axios from "axios";

const API_BASE = import.meta.env.VITE_API_URL || "";

/**
 * Upload an invoice file for extraction.
 * If it's a zip file, uses the bulk endpoint.
 * @param {File} file - The invoice file to upload
 * @returns {Promise<object>} - SUCCESS or REJECTED response from the backend
 */
export async function extractInvoice(file) {
  const formData = new FormData();
  const ext = file.name.split(".").pop()?.toLowerCase() || "";

  if (ext === "zip") {
    // Use bulk endpoint for zip files
    formData.append("invoice_files", file);
    const response = await axios.post(`${API_BASE}/api/extract-bulk`, formData, {
      headers: { "Content-Type": "multipart/form-data" },
    });
    return response.data;
  }

  // Single file extraction
  formData.append("invoice_file", file);
  const response = await axios.post(`${API_BASE}/api/extract`, formData, {
    headers: { "Content-Type": "multipart/form-data" },
  });
  return response.data;
}

/**
 * Send extracted invoice data to DB and trigger Agent 2 validation.
 * @param {object} extractionData - The full extraction result from the backend
 * @returns {Promise<object>} - Validation result with status and checks
 */
export async function sendToValidation(extractionData) {
  const response = await axios.post(`${API_BASE}/api/validate`, extractionData);
  return response.data;
}

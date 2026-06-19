import React, { useState, useRef, useCallback } from "react";

const ALLOWED_EXTENSIONS = ["pdf", "tiff", "tif", "jpg", "jpeg", "png", "zip"];
const MAX_FILE_SIZE = 10 * 1024 * 1024; // 10MB

/**
 * Validates a file against allowed extensions and size constraints.
 * @param {File} file
 * @returns {{ valid: boolean, error: string | null }}
 */
export function validateFile(file) {
  if (!file) {
    return { valid: false, error: "No file selected." };
  }

  const extension = file.name.split(".").pop()?.toLowerCase() || "";
  if (!ALLOWED_EXTENSIONS.includes(extension)) {
    return {
      valid: false,
      error: `Unsupported file format ".${extension}". Please upload a PDF, TIFF, JPG, or PNG file.`,
    };
  }

  if (file.size > MAX_FILE_SIZE) {
    return {
      valid: false,
      error: "File exceeds the maximum size of 10MB. Please reduce the file size and try again.",
    };
  }

  return { valid: true, error: null };
}

/**
 * File upload component with drag-and-drop and file browser.
 * Validates file type (PDF, TIFF, JPG, PNG) and size (max 10MB) client-side.
 * Displays inline errors for invalid files.
 * Shows processing indicator during upload/extraction.
 */
export function Upload({ onFileSubmit, isProcessing }) {
  const [dragActive, setDragActive] = useState(false);
  const [validationError, setValidationError] = useState(null);
  const [selectedFile, setSelectedFile] = useState(null);
  const fileInputRef = useRef(null);

  const handleFile = useCallback(
    (file) => {
      setValidationError(null);
      setSelectedFile(null);

      const { valid, error } = validateFile(file);
      if (!valid) {
        setValidationError(error);
        return;
      }

      setSelectedFile(file);
      onFileSubmit(file);
    },
    [onFileSubmit]
  );

  const handleDragEnter = useCallback((e) => {
    e.preventDefault();
    e.stopPropagation();
    setDragActive(true);
  }, []);

  const handleDragLeave = useCallback((e) => {
    e.preventDefault();
    e.stopPropagation();
    setDragActive(false);
  }, []);

  const handleDragOver = useCallback((e) => {
    e.preventDefault();
    e.stopPropagation();
    setDragActive(true);
  }, []);

  const handleDrop = useCallback(
    (e) => {
      e.preventDefault();
      e.stopPropagation();
      setDragActive(false);

      const file = e.dataTransfer?.files?.[0];
      if (file) {
        handleFile(file);
      }
    },
    [handleFile]
  );

  const handleFileSelect = useCallback(
    (e) => {
      const file = e.target.files?.[0];
      if (file) {
        handleFile(file);
      }
      // Reset input so the same file can be selected again
      e.target.value = "";
    },
    [handleFile]
  );

  const handleBrowseClick = useCallback(() => {
    fileInputRef.current?.click();
  }, []);

  if (isProcessing) {
    return (
      <div className="flex flex-col items-center justify-center py-12" role="status" aria-label="Processing">
        <svg
          className="animate-spin h-10 w-10 text-blue-600 mb-4"
          xmlns="http://www.w3.org/2000/svg"
          fill="none"
          viewBox="0 0 24 24"
          aria-hidden="true"
        >
          <circle
            className="opacity-25"
            cx="12"
            cy="12"
            r="10"
            stroke="currentColor"
            strokeWidth="4"
          />
          <path
            className="opacity-75"
            fill="currentColor"
            d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"
          />
        </svg>
        <p className="text-gray-600 font-medium">Processing your invoice...</p>
        <p className="text-gray-400 text-sm mt-1">This may take a few seconds</p>
      </div>
    );
  }

  return (
    <div className="w-full">
      <div
        className={`relative border-2 border-dashed rounded-lg p-8 text-center transition-colors ${
          dragActive
            ? "border-blue-500 bg-blue-50"
            : "border-gray-300 hover:border-gray-400"
        }`}
        onDragEnter={handleDragEnter}
        onDragLeave={handleDragLeave}
        onDragOver={handleDragOver}
        onDrop={handleDrop}
        data-testid="drop-zone"
      >
        <input
          ref={fileInputRef}
          type="file"
          className="hidden"
          accept=".pdf,.tiff,.tif,.jpg,.jpeg,.png,.zip"
          onChange={handleFileSelect}
          aria-label="File upload"
        />

        <svg
          className="mx-auto h-12 w-12 text-gray-400"
          stroke="currentColor"
          fill="none"
          viewBox="0 0 48 48"
          aria-hidden="true"
        >
          <path
            d="M28 8H12a4 4 0 00-4 4v20m32-12v8m0 0v8a4 4 0 01-4 4H12a4 4 0 01-4-4v-4m32-4l-3.172-3.172a4 4 0 00-5.656 0L28 28M8 32l9.172-9.172a4 4 0 015.656 0L28 28m0 0l4 4m4-24h8m-4-4v8m-12 4h.02"
            strokeWidth="2"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
        </svg>

        <div className="mt-4">
          <p className="text-gray-600">
            Drag and drop your invoice here, or{" "}
            <button
              type="button"
              onClick={handleBrowseClick}
              className="text-blue-600 hover:text-blue-700 font-medium underline focus:outline-none focus:ring-2 focus:ring-blue-500 focus:ring-offset-2 rounded"
            >
              browse files
            </button>
          </p>
          <p className="text-gray-400 text-sm mt-2">
            Supported formats: PDF, TIFF, JPG, PNG, ZIP (max 10MB)
          </p>
        </div>
      </div>

      {validationError && (
        <div
          className="mt-3 p-3 bg-red-50 border border-red-200 rounded-md flex items-start gap-2"
          role="alert"
        >
          <svg
            className="h-5 w-5 text-red-500 flex-shrink-0 mt-0.5"
            viewBox="0 0 20 20"
            fill="currentColor"
            aria-hidden="true"
          >
            <path
              fillRule="evenodd"
              d="M10 18a8 8 0 100-16 8 8 0 000 16zM8.28 7.22a.75.75 0 00-1.06 1.06L8.94 10l-1.72 1.72a.75.75 0 101.06 1.06L10 11.06l1.72 1.72a.75.75 0 101.06-1.06L11.06 10l1.72-1.72a.75.75 0 00-1.06-1.06L10 8.94 8.28 7.22z"
              clipRule="evenodd"
            />
          </svg>
          <p className="text-red-700 text-sm">{validationError}</p>
        </div>
      )}
    </div>
  );
}

export default Upload;

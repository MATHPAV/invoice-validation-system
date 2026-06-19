import React from "react";

/**
 * Displays rejection/error responses in non-technical, supplier-friendly language.
 * Shows error code (subtle reference), supplier-facing message, and recommended action.
 * Provides [Upload Another] button to retry.
 *
 * @param {object} props
 * @param {object} props.error - The rejection response object
 * @param {string} props.error.error_code - Error code (e.g., "QA_001", "FORMAT_001")
 * @param {string} props.error.error_message - Supplier-facing error message
 * @param {string} props.error.supplier_action - Recommended action for the supplier
 * @param {object} [props.error.details] - Additional details (affected_fields, quality_score, timestamp)
 * @param {function} props.onUploadAnother - Callback to reset and upload a new file
 */
export function ErrorDisplay({ error, onUploadAnother }) {
  if (!error) return null;

  const { error_code, error_message, supplier_action } = error;

  return (
    <div className="w-full max-w-lg mx-auto">
      <div className="bg-red-50 border border-red-200 rounded-lg p-6 shadow-sm">
        {/* Icon and heading */}
        <div className="flex items-center gap-3 mb-4">
          <div className="flex-shrink-0 w-10 h-10 bg-amber-100 rounded-full flex items-center justify-center">
            <svg
              className="w-5 h-5 text-amber-600"
              fill="none"
              stroke="currentColor"
              viewBox="0 0 24 24"
              aria-hidden="true"
            >
              <path
                strokeLinecap="round"
                strokeLinejoin="round"
                strokeWidth={2}
                d="M12 9v2m0 4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z"
              />
            </svg>
          </div>
          <h2 className="text-lg font-semibold text-gray-800">
            We couldn't process your invoice
          </h2>
        </div>

        {/* Error message - prominently displayed */}
        <p className="text-gray-700 text-base mb-4">{error_message}</p>

        {/* Supplier action - guidance */}
        {supplier_action && (
          <div className="bg-amber-50 border border-amber-200 rounded-md p-4 mb-4">
            <p className="text-sm font-medium text-amber-800 mb-1">
              What you can do:
            </p>
            <p className="text-sm text-amber-700">{supplier_action}</p>
          </div>
        )}

        {/* Error code - subtle reference */}
        {error_code && (
          <p className="text-xs text-gray-400 mb-5">
            Reference: {error_code}
          </p>
        )}

        {/* Upload Another button */}
        <button
          onClick={onUploadAnother}
          className="w-full py-2.5 px-4 bg-blue-600 hover:bg-blue-700 text-white font-medium rounded-md transition-colors focus:outline-none focus:ring-2 focus:ring-blue-500 focus:ring-offset-2"
        >
          Upload Another
        </button>
      </div>
    </div>
  );
}

export default ErrorDisplay;

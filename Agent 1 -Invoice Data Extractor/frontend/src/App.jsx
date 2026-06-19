import React, { useState, useCallback } from "react";
import { Upload } from "./components/Upload";
import { Results } from "./components/Results";
import { ErrorDisplay } from "./components/ErrorDisplay";
import { extractInvoice, sendToValidation } from "./api/extract";

function App() {
  const [appState, setAppState] = useState("idle"); // idle | processing | success | validating | validated | error
  const [resultData, setResultData] = useState(null);
  const [validationData, setValidationData] = useState(null);
  const [errorData, setErrorData] = useState(null);

  const handleFileSubmit = useCallback(async (file) => {
    setAppState("processing");
    setResultData(null);
    setErrorData(null);

    try {
      const data = await extractInvoice(file);

      if (data.status === "SUCCESS") {
        setResultData(data);
        setAppState("success");
      } else if (data.total !== undefined) {
        // Bulk upload response — show results directly
        setResultData(data);
        setAppState("bulk_complete");
      } else {
        // REJECTED response
        setErrorData(data);
        setAppState("error");
      }
    } catch (err) {
      if (err.response && err.response.data) {
        // Server returned a structured rejection/error response
        setErrorData(err.response.data);
      } else {
        // Network error or no response from server
        setErrorData({
          error_code: "NETWORK",
          error_message: "Connection error, please try again",
          supplier_action: "Check your internet connection and try again",
        });
      }
      setAppState("error");
    }
  }, []);

  const handleSendToValidation = useCallback(async () => {
    if (!resultData) return;

    setAppState("validating");
    try {
      const data = await sendToValidation(resultData);
      setValidationData(data);
      setAppState("validated");
    } catch (err) {
      if (err.response && err.response.data) {
        setValidationData(err.response.data);
      } else {
        setValidationData({ validation: { status: "ERROR", message: "Connection error" } });
      }
      setAppState("validated");
    }
  }, [resultData]);

  const handleUploadAnother = useCallback(() => {
    setAppState("idle");
    setResultData(null);
    setValidationData(null);
    setErrorData(null);
  }, []);

  return (
    <div className="min-h-screen bg-gray-50">
      <header className="bg-white shadow-sm border-b border-gray-200">
        <div className="max-w-4xl mx-auto px-4 py-4">
          <h1 className="text-2xl font-semibold text-gray-800">
            Invoice Data Extractor
          </h1>
          <p className="text-sm text-gray-500 mt-1">
            Upload an invoice to extract structured data
          </p>
        </div>
      </header>

      <main className="max-w-4xl mx-auto px-4 py-8">
        <div className="bg-white rounded-lg shadow-sm border border-gray-200 p-6">
          {(appState === "idle" || appState === "processing") && (
            <Upload
              onFileSubmit={handleFileSubmit}
              isProcessing={appState === "processing"}
            />
          )}

          {appState === "success" && resultData && (
            <Results
              data={resultData}
              onSendToValidation={handleSendToValidation}
              onUploadAnother={handleUploadAnother}
            />
          )}

          {appState === "bulk_complete" && resultData && (
            <div className="space-y-4">
              <div className="rounded-lg border p-4 bg-blue-50 border-blue-200">
                <h3 className="text-lg font-semibold text-blue-800">
                  Bulk Processing Complete
                </h3>
                <div className="flex gap-4 mt-2">
                  <span className="text-sm font-medium text-gray-700">Total: {resultData.total}</span>
                  {resultData.results && (
                    <>
                      <span className="text-sm font-medium text-green-700">
                        ✅ Passed: {resultData.results.filter(r => r.status === "VALIDATED").length}
                      </span>
                      <span className="text-sm font-medium text-red-700">
                        ❌ Failed: {resultData.results.filter(r => r.status !== "VALIDATED").length}
                      </span>
                    </>
                  )}
                </div>
              </div>

              {resultData.results && resultData.results.length > 0 && (
                <div className="rounded-lg border border-gray-200 overflow-hidden">
                  <table className="w-full text-sm">
                    <thead className="bg-gray-50">
                      <tr>
                        <th className="px-4 py-2 text-left font-medium text-gray-600">Invoice #</th>
                        <th className="px-4 py-2 text-left font-medium text-gray-600">File</th>
                        <th className="px-4 py-2 text-center font-medium text-gray-600">Validation</th>
                        <th className="px-4 py-2 text-left font-medium text-gray-600">Reason (if failed)</th>
                      </tr>
                    </thead>
                    <tbody>
                      {resultData.results.map((inv, i) => (
                        <tr key={i} className={`border-t ${inv.status === "VALIDATED" ? "bg-green-50" : "bg-red-50"}`}>
                          <td className="px-4 py-3 font-medium">{inv.invoice_number}</td>
                          <td className="px-4 py-3 text-xs text-gray-500">{inv.filename}</td>
                          <td className="px-4 py-3 text-center">
                            <span className={`inline-block px-3 py-1 rounded-full text-xs font-bold ${
                              inv.status === "VALIDATED"
                                ? "bg-green-200 text-green-800"
                                : "bg-red-200 text-red-800"
                            }`}>
                              {inv.status === "VALIDATED" ? "✅ PASSED" : "❌ FAILED"}
                            </span>
                          </td>
                          <td className="px-4 py-3 text-sm text-red-700 font-medium">
                            {inv.flags && inv.flags.length > 0
                              ? inv.flags.map((flag, fi) => <div key={fi}>{flag}</div>)
                              : <span className="text-green-600">All checks passed</span>}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}

              <button
                onClick={handleUploadAnother}
                className="px-4 py-2 bg-gray-200 text-gray-700 rounded-md hover:bg-gray-300 transition-colors text-sm font-medium"
              >
                Upload Another
              </button>
            </div>
          )}

          {appState === "validating" && (
            <div className="text-center py-8">
              <p className="text-gray-600">Sending to validation...</p>
            </div>
          )}

          {appState === "validated" && validationData && (
            <div className="space-y-4">
              <div className={`rounded-lg border p-4 ${
                validationData.validation?.status === "VALIDATED"
                  ? "bg-green-50 border-green-200"
                  : "bg-amber-50 border-amber-200"
              }`}>
                <h3 className="text-lg font-semibold">
                  Validation Result: {validationData.validation?.status || "Unknown"}
                </h3>
                <p className="text-sm text-gray-600 mt-1">
                  Recommendation: {validationData.validation?.recommendation || "N/A"}
                </p>
                {validationData.validation?.checks && (
                  <ul className="mt-3 space-y-1">
                    {validationData.validation.checks.map((check, i) => (
                      <li key={i} className="text-sm flex items-center gap-2">
                        <span>{check.passed ? "✅" : "❌"}</span>
                        <span className="font-medium">{check.name}:</span>
                        <span className="text-gray-600">{check.message}</span>
                      </li>
                    ))}
                  </ul>
                )}
                {validationData.validation?.flags?.length > 0 && (
                  <div className="mt-3 p-2 bg-red-50 rounded border border-red-200">
                    <p className="text-sm font-medium text-red-700">Flags:</p>
                    <ul className="list-disc list-inside text-sm text-red-600">
                      {validationData.validation.flags.map((flag, i) => (
                        <li key={i}>{flag}</li>
                      ))}
                    </ul>
                  </div>
                )}
              </div>
              <button
                onClick={handleUploadAnother}
                className="px-4 py-2 bg-gray-200 text-gray-700 rounded-md hover:bg-gray-300 transition-colors text-sm font-medium"
              >
                Upload Another
              </button>
            </div>
          )}

          {appState === "error" && errorData && (
            <ErrorDisplay
              error={errorData}
              onUploadAnother={handleUploadAnother}
            />
          )}
        </div>
      </main>
    </div>
  );
}

export default App;

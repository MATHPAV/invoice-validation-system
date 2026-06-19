import { describe, it, expect, vi } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";
import { Upload, validateFile } from "./Upload";

describe("validateFile", () => {
  it("accepts valid PDF file", () => {
    const file = new File(["content"], "invoice.pdf", { type: "application/pdf" });
    Object.defineProperty(file, "size", { value: 1024 });
    expect(validateFile(file)).toEqual({ valid: true, error: null });
  });

  it("accepts valid JPG file (case-insensitive)", () => {
    const file = new File(["content"], "photo.JPG", { type: "image/jpeg" });
    Object.defineProperty(file, "size", { value: 1024 });
    expect(validateFile(file)).toEqual({ valid: true, error: null });
  });

  it("accepts valid TIFF file", () => {
    const file = new File(["content"], "scan.tiff", { type: "image/tiff" });
    Object.defineProperty(file, "size", { value: 5000 });
    expect(validateFile(file)).toEqual({ valid: true, error: null });
  });

  it("accepts valid PNG file", () => {
    const file = new File(["content"], "image.png", { type: "image/png" });
    Object.defineProperty(file, "size", { value: 5000 });
    expect(validateFile(file)).toEqual({ valid: true, error: null });
  });

  it("rejects unsupported extension", () => {
    const file = new File(["content"], "document.docx", { type: "application/msword" });
    Object.defineProperty(file, "size", { value: 1024 });
    const result = validateFile(file);
    expect(result.valid).toBe(false);
    expect(result.error).toContain("Unsupported file format");
  });

  it("rejects file exceeding 10MB", () => {
    const file = new File(["content"], "large.pdf", { type: "application/pdf" });
    Object.defineProperty(file, "size", { value: 10 * 1024 * 1024 + 1 });
    const result = validateFile(file);
    expect(result.valid).toBe(false);
    expect(result.error).toContain("maximum size of 10MB");
  });

  it("accepts file exactly 10MB", () => {
    const file = new File(["content"], "exact.pdf", { type: "application/pdf" });
    Object.defineProperty(file, "size", { value: 10 * 1024 * 1024 });
    expect(validateFile(file)).toEqual({ valid: true, error: null });
  });

  it("rejects null file", () => {
    const result = validateFile(null);
    expect(result.valid).toBe(false);
    expect(result.error).toContain("No file selected");
  });
});

describe("Upload component", () => {
  it("renders the drop zone and browse button", () => {
    render(<Upload onFileSubmit={vi.fn()} isProcessing={false} />);
    expect(screen.getByText(/drag and drop/i)).toBeInTheDocument();
    expect(screen.getByText("browse files")).toBeInTheDocument();
    expect(screen.getByText(/supported formats/i)).toBeInTheDocument();
  });

  it("shows processing indicator when isProcessing is true", () => {
    render(<Upload onFileSubmit={vi.fn()} isProcessing={true} />);
    expect(screen.getByText(/processing your invoice/i)).toBeInTheDocument();
    expect(screen.getByRole("status")).toBeInTheDocument();
  });

  it("does not show drop zone when processing", () => {
    render(<Upload onFileSubmit={vi.fn()} isProcessing={true} />);
    expect(screen.queryByTestId("drop-zone")).not.toBeInTheDocument();
  });

  it("shows error for invalid file type on file select", () => {
    const onFileSubmit = vi.fn();
    render(<Upload onFileSubmit={onFileSubmit} isProcessing={false} />);

    const input = screen.getByLabelText("File upload");
    const file = new File(["content"], "test.exe", { type: "application/exe" });
    Object.defineProperty(file, "size", { value: 1024 });

    fireEvent.change(input, { target: { files: [file] } });

    expect(screen.getByRole("alert")).toBeInTheDocument();
    expect(screen.getByText(/unsupported file format/i)).toBeInTheDocument();
    expect(onFileSubmit).not.toHaveBeenCalled();
  });

  it("shows error for oversized file", () => {
    const onFileSubmit = vi.fn();
    render(<Upload onFileSubmit={onFileSubmit} isProcessing={false} />);

    const input = screen.getByLabelText("File upload");
    const file = new File(["content"], "big.pdf", { type: "application/pdf" });
    Object.defineProperty(file, "size", { value: 11 * 1024 * 1024 });

    fireEvent.change(input, { target: { files: [file] } });

    expect(screen.getByRole("alert")).toBeInTheDocument();
    expect(screen.getByText(/maximum size of 10MB/i)).toBeInTheDocument();
    expect(onFileSubmit).not.toHaveBeenCalled();
  });

  it("calls onFileSubmit for valid file", () => {
    const onFileSubmit = vi.fn();
    render(<Upload onFileSubmit={onFileSubmit} isProcessing={false} />);

    const input = screen.getByLabelText("File upload");
    const file = new File(["content"], "invoice.pdf", { type: "application/pdf" });
    Object.defineProperty(file, "size", { value: 1024 });

    fireEvent.change(input, { target: { files: [file] } });

    expect(onFileSubmit).toHaveBeenCalledWith(file);
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("highlights drop zone on drag enter", () => {
    render(<Upload onFileSubmit={vi.fn()} isProcessing={false} />);
    const dropZone = screen.getByTestId("drop-zone");

    fireEvent.dragEnter(dropZone, { dataTransfer: { files: [] } });

    expect(dropZone.className).toContain("border-blue-500");
  });

  it("handles file drop with valid file", () => {
    const onFileSubmit = vi.fn();
    render(<Upload onFileSubmit={onFileSubmit} isProcessing={false} />);
    const dropZone = screen.getByTestId("drop-zone");

    const file = new File(["content"], "invoice.png", { type: "image/png" });
    Object.defineProperty(file, "size", { value: 2048 });

    fireEvent.drop(dropZone, { dataTransfer: { files: [file] } });

    expect(onFileSubmit).toHaveBeenCalledWith(file);
  });

  it("handles file drop with invalid file", () => {
    const onFileSubmit = vi.fn();
    render(<Upload onFileSubmit={onFileSubmit} isProcessing={false} />);
    const dropZone = screen.getByTestId("drop-zone");

    const file = new File(["content"], "file.txt", { type: "text/plain" });
    Object.defineProperty(file, "size", { value: 100 });

    fireEvent.drop(dropZone, { dataTransfer: { files: [file] } });

    expect(screen.getByRole("alert")).toBeInTheDocument();
    expect(onFileSubmit).not.toHaveBeenCalled();
  });
});

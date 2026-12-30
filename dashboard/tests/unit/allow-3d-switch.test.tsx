/**
 * components/Allow3DSwitch.tsx (TMDEV-272): one switch, shown inside Freestyle.
 * It can be turned on only while a GPU works. One that is on stays clickable
 * when the GPU has gone, so a person can turn it off, and says what the missing
 * GPU means.
 */
import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { Allow3DSwitch } from "@/components/Allow3DSwitch";
import type { GpuStatus } from "@/lib/types";

const gpu = (status: GpuStatus["status"]) => ({ status });

describe("Allow3DSwitch", () => {
  it("is a switch named Allow 3D that reports a click", () => {
    const onChange = vi.fn();
    render(<Allow3DSwitch testId="s" checked={false} gpu={gpu("working")} onChange={onChange} />);
    const input = screen.getByRole("switch", { name: "Allow 3D" }) as HTMLInputElement;
    expect(input).toBe(screen.getByTestId("s"));
    expect(input.checked).toBe(false);
    expect(input.disabled).toBe(false);
    expect(screen.queryByTestId("s-note")).toBeNull();
    fireEvent.click(input);
    expect(onChange).toHaveBeenCalledWith(true);
  });

  it.each([
    ["not_usable", "Needs a working GPU"],
    ["not_configured", "Needs a working GPU"],
    ["unknown", "GPU not tested yet"],
  ] as const)("cannot be turned on while the GPU is %s, and says why", (status, note) => {
    const onChange = vi.fn();
    render(<Allow3DSwitch testId="s" checked={false} gpu={gpu(status)} onChange={onChange} />);
    const input = screen.getByTestId("s") as HTMLInputElement;
    expect(input.disabled).toBe(true);
    expect(screen.getByTestId("s-note").textContent).toBe(note);
    fireEvent.click(input);
    expect(onChange).not.toHaveBeenCalled();
  });

  it("fails closed before the GPU status has loaded", () => {
    render(<Allow3DSwitch testId="s" checked={false} gpu={null} onChange={() => {}} />);
    expect((screen.getByTestId("s") as HTMLInputElement).disabled).toBe(true);
    expect(screen.getByTestId("s-note").textContent).toBe("Checking the GPU…");
  });

  it("in its compact form shows a checkbox and 3D, with the reason in the hover text alone", () => {
    render(<Allow3DSwitch compact testId="s" checked={false} gpu={gpu("not_usable")} onChange={() => {}} />);
    const input = screen.getByRole("switch", { name: "Allow 3D" }) as HTMLInputElement;
    expect(input.disabled).toBe(true);
    const label = input.closest("label")!;
    expect(label.textContent).toBe("3D");
    expect(label.title).toMatch(/Needs a working GPU\.$/);
    expect(screen.queryByTestId("s-note")).toBeNull();
  });

  it("stays on and can be turned off after the GPU has gone", () => {
    const onChange = vi.fn();
    render(<Allow3DSwitch testId="s" checked gpu={gpu("not_usable")} onChange={onChange} />);
    const input = screen.getByTestId("s") as HTMLInputElement;
    expect(input.checked).toBe(true);
    expect(input.disabled).toBe(false);
    expect(screen.getByTestId("s-note").textContent)
      .toBe("No renderer's GPU is working now. Videos are drawn in 2D until one is.");
    fireEvent.click(input);
    expect(onChange).toHaveBeenCalledWith(false);
  });
});

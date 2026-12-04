// @vitest-environment jsdom
import React from "react";
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, it } from "vitest";
import GeminiMarkdown from "./GeminiMarkdown";

afterEach(cleanup);

it("renders common Markdown blocks and inline formatting", () => {
  render(
    <GeminiMarkdown content={"## Roteiro\n\n**Manhã** em Teresina.\n\n- Museu\n- *Acarajé*"} />,
  );

  expect(screen.getByRole("heading", { name: "Roteiro" })).toBeTruthy();
  expect(screen.getByText("Manhã").closest("strong")).toBeTruthy();
  expect(screen.getByText("Museu").closest("li")).toBeTruthy();
  expect(screen.getByText("Acarajé").closest("em")).toBeTruthy();
  expect(screen.getByText("Manhã").closest("p").textContent).toContain(
    "Teresina",
  );
});

it("renders HTML as inert text and sets RTL for Arabic", () => {
  const { container } = render(
    <GeminiMarkdown
      content={"<img src=x onerror=alert(1)>\n\n**Parque Nacional de Sete Cidades**"}
      language="ar"
    />,
  );

  expect(container.querySelector("img")).toBeNull();
  expect(screen.getByText("<img src=x onerror=alert(1)>")).toBeTruthy();
  expect(container.querySelector(".gemini-markdown").getAttribute("dir")).toBe(
    "rtl",
  );
  expect(
    container.querySelector("strong bdi").getAttribute("dir"),
  ).toBe("auto");
});

it("uses automatic text direction outside Arabic", () => {
  const { container } = render(<GeminiMarkdown content="Hello" language="en" />);
  expect(container.querySelector(".gemini-markdown").getAttribute("dir")).toBe(
    "auto",
  );
});

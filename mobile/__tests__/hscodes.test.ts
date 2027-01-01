/// <reference types="jest" />
import { formatCode, searchCodes } from "../src/lib/hscodes";
import type { HsCode } from "../src/lib/types";

const mk = (code: string, description: string, keywords: string[] = [], hs6d = ""): HsCode => ({
  code, hs6: code.slice(0, 6), heading: code.slice(0, 4), chapter: code.slice(0, 2), description, hs6_description: hs6d,
  heading_description: "", keywords, unit: "kg", tracked_crop: null });

const items = [
  mk("07031011", "Onions: Rose onion", ["onion", "rose onion", "कांदा"], "Vegetables; onions and shallots"),
  mk("07031019", "Onions: Other", ["onion", "kanda", "कांदा"], "Vegetables; onions and shallots"),
  mk("07122000", "Onions, dried", ["dehydrated onion"], "Vegetables; onions, dried"),
  mk("08045021", "Mangoes, fresh: Alphonso (Hapus)", ["mango", "hapus", "आंबा"]),
];

test("code formatting", () => {
  expect(formatCode("07031019")).toBe("0703 10 19");
});

test("search by code prefix, name, local name and several words", () => {
  expect(searchCodes(items, "0703").map((i) => i.code)).toEqual(["07031011", "07031019"]);
  expect(searchCodes(items, "0703 10 19").map((i) => i.code)).toEqual(["07031019"]);
  expect(searchCodes(items, "kanda").map((i) => i.code)).toEqual(["07031019"]);
  expect(searchCodes(items, "कांदा").map((i) => i.code)).toEqual(["07031011", "07031019"]);
  expect(searchCodes(items, "onion").map((i) => i.code)).toEqual(["07031011", "07031019", "07122000"]);
  expect(searchCodes(items, "alphonso mango").map((i) => i.code)).toEqual(["08045021"]);
  expect(searchCodes(items, "ONIONS DRIED").map((i) => i.code)).toEqual(["07122000"]);
  expect(searchCodes(items, "xyz")).toEqual([]);
  expect(searchCodes(items, "").length).toBe(4);
});

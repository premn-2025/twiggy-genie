// Run with: npm test
import assert from "node:assert/strict";
import { test } from "node:test";
import { pickVoice, sayable, whyThis } from "./words.ts";

const dish = { price: 180, rating: 4.6, eta_min: 25 };

test("the why line uses the dish's own values and the limits that apply", () => {
  assert.equal(whyThis(dish, { budget: 300, max_eta_min: 40 }), "rated 4.6, about 25 min (your limit is 40), ₹120 under your ₹300 limit before delivery");
});

test("the why line never claims a limit that is missing or broken", () => {
  assert.equal(whyThis(dish, { budget: 150, max_eta_min: null }), "rated 4.6, about 25 min, ₹180 before delivery");
  assert.equal(whyThis(dish, { budget: 180, max_eta_min: 20 }), "rated 4.6, about 25 min, ₹180 before delivery");
});

const us = { lang: "en-US", localService: true }, india = { lang: "en_IN", localService: true }, hindi = { lang: "hi-IN", localService: true };

test("replies get an Indian English or a Hindi voice when the device has one", () => {
  assert.equal(pickVoice("Shall I add it?", [us, hindi, india]), india);
  assert.equal(pickVoice("Shall I add it?", [hindi, us]), us);
  assert.equal(pickVoice("Ye aapke liye hai", [us, india, hindi]), hindi);
  assert.equal(pickVoice("Ye aapke liye hai", [us, india]), india);
  assert.equal(pickVoice("यह आपके लिए है", [us, hindi]), hindi);
});

test("no voice is better than a wrong or an online one", () => {
  assert.equal(pickVoice("यह आपके लिए है", [us, india]), null);
  assert.equal(pickVoice("Hello", [{ ...us, localService: false }]), null);
  assert.equal(pickVoice("Hello", []), null);
});

test("amounts are said as words", () => {
  assert.equal(sayable("Total ₹1,240.50, limit ₹300, about 20 minutes."), "Total 1240.50 rupees, limit 300 rupees, about 20 minutes.");
  assert.equal(sayable("कुल ₹300"), "कुल 300 रुपये");
});

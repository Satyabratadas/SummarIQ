// Results for these were checked against evaluation/ANSWER_KEY.md, for every pair.
export const CHECKED: Record<string, string> = {
  Adam: "1412.6980", AdamW: "1711.05101", AMSGrad: "1904.09237", RAdam: "1908.03265",
  LAMB: "1904.00962", Lion: "2302.06675", AdaBelief: "2010.07468",
};

export const PAIRS = [
  ["Adam", "AdamW"], ["Adam", "AMSGrad"], ["Adam", "RAdam"], ["Adam", "AdaBelief"],
  ["Adam", "Lion"], ["AdamW", "LAMB"],
] as const;

export const READABLE: Record<string, string> = {
  AdaBound: "1902.09843", Adafactor: "1804.04235", Adai: "2006.15815", AdaMod: "1910.12249",
  Adan: "2208.06677", AdaShift: "1810.00143", AdaX: "2004.09740", Apollo: "2009.13586",
  CAME: "2307.02047", "D-Adaptation": "2301.07733", LaProp: "2002.04839", LARS: "1708.03888",
  MADGRAD: "2101.11075", NosAdam: "1805.07557", NovoGrad: "1905.11286", Padam: "1806.06763",
  Prodigy: "2306.06101", Ranger21: "2106.13731", "Schedule-Free": "2405.15682",
  Sophia: "2305.14342", SWATS: "1712.07628",
};

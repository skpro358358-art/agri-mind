// Row of large chips to switch crop. Hidden when only one crop is active.
import { ScrollView, View } from "react-native";

import { api } from "@/lib/api";
import { marketName, useSession } from "@/lib/session";
import type { Commodity } from "@/lib/types";
import { cropColor } from "@/lib/colors";

import { Chip, Logo, useAsync, useLogoInRow } from "./ui";

export function useCommodities() {
  return useAsync(() => api.commodities().then((r) => r.data), []);
}

export const cropName = (c: Commodity | undefined, code: string, lang: Parameters<typeof marketName>[1]) =>
  c ? marketName(c, lang) : code;

export function CropPicker() {
  const { crop, setCrop, lang, t } = useSession();
  const list = useCommodities();
  const items = list.data ?? [];
  useLogoInRow();                   // this row carries the logo at its right end
  return (
    <View style={{ flexDirection: "row", alignItems: "center", gap: 12 }}>
      <View style={{ flex: 1 }} accessibilityLabel={t("crop")}>
        {items.length >= 2 ? (
          <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ gap: 8, paddingVertical: 4 }}>
            {items.map((c) => (
              <Chip key={c.code} label={marketName(c, lang)} selected={crop === c.code} onPress={() => setCrop(c.code)} color={cropColor(c.code)} />
            ))}
          </ScrollView>
        ) : null}
      </View>
      <Logo />
    </View>
  );
}

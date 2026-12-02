"use client";

import { ScreenTitle } from "@/components/ui/ScreenTitle";

import { currencyLabel, num } from "../../core/format";
import { invalidateResource, useResource } from "../../state/resources";
import { useMini } from "../../state/store";
import { Settled } from "../../ui/ScreenState";
import { AttentionList, PanelShortcuts, RESELLER_STATS, type OpsData } from "./opsKit";
import { Block, HeroCard, StatGrid } from "./parts";

/** Shop hero: revenue, the bot's state and its username (which sat alone above the card before). */
function ShopHero({ ops }: { ops: OpsData }) {
  const shop = ops.shop ?? {};
  const bot = String(shop.bot_username || "");
  return (
    <HeroCard
      label="درآمد فروشگاه"
      unit={currencyLabel()}
      chip={shop.active ? "ربات فعال" : "ربات غیرفعال"}
      value={num(ops.stats?.revenue)}
      ariaLabel="فروشگاه من"
    >
      {bot ? <bdi className="ltr">@{bot}</bdi> : null}
    </HeroCard>
  );
}

function ResellerOps({ ops }: { ops: OpsData }) {
  const { go, openPanelPath } = useMini();
  return (
    <>
      <ShopHero ops={ops} />
      <Block title="نیاز به اقدام" icon="solar:bell-bold" tone="yellow">
        <AttentionList ops={ops} onGo={(view) => go(view)} onPanel={openPanelPath} />
      </Block>
      <Block title="میانبرها" icon="solar:widget-bold" tone="blue">
        <PanelShortcuts ops={ops} onGo={(view) => go(view)} onPanel={openPanelPath} />
      </Block>
      <Block title="آمار فروشگاه" icon="solar:chart-2-bold" tone="teal">
        <StatGrid stats={ops.stats ?? {}} specs={RESELLER_STATS} format={num} />
      </Block>
    </>
  );
}

/** Admin «میانبرها» (receipt review and web-panel links) or the reseller's «فروشگاه من». */
export function OpsScreen() {
  const { persona, go, openPanelPath } = useMini();
  const ops = useResource<OpsData>("ops");
  const reseller = persona === "reseller";
  return (
    <>
      <ScreenTitle title={reseller ? "فروشگاه من" : "میانبرها"} />
      <Settled resource={ops} onRetry={() => invalidateResource("ops")}>
        {(data) =>
          reseller ? (
            <ResellerOps ops={data} />
          ) : (
            <Block title="عملیات و پنل وب" icon="solar:widget-bold" tone="blue">
              <PanelShortcuts ops={data} onGo={(view) => go(view)} onPanel={openPanelPath} />
            </Block>
          )
        }
      </Settled>
    </>
  );
}

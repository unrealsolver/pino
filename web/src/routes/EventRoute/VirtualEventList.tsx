import { Box, Paper, Text } from "@mantine/core";
import classes from "./VirtualEventList.module.css";
import { useWindowVirtualizer } from "@tanstack/react-virtual";
import { useCallback, useLayoutEffect, useRef, useState, type MouseEvent } from "react";

import type { EventItem } from "../../api";
import { EventLine } from "./EventLine";
import { HiddenDayControl } from "./HiddenDayControl";
import { PosterPreview } from "./PosterPreview";
import type { VirtualListItem } from "./utils";

type FeedScrollPosition = {
  rowKey?: string;
  offset: number;
  scrollY: number;
};

const restoredEntries = new WeakSet<object>();

export function VirtualEventList({
  items,
  timeZone,
  hiddenEventIds,
  onHideEvent,
  onShowEvent
}: {
  items: VirtualListItem[];
  timeZone: string;
  hiddenEventIds: Set<string>;
  onHideEvent: (eventId: string) => void;
  onShowEvent: (eventId: string) => void;
}) {
  const listRef = useRef<HTMLDivElement>(null);
  const [posterEvent, setPosterEvent] = useState<EventItem | null>(null);
  const [scrollMargin, setScrollMargin] = useState(0);
  const getVirtualItemKey = useCallback((index: number) => items[index]?.key ?? index, [items]);
  const updateScrollMargin = useCallback(() => {
    const list = listRef.current;
    if (!list) return;
    const nextScrollMargin = list.getBoundingClientRect().top + window.scrollY;
    setScrollMargin((current) => (current === nextScrollMargin ? current : nextScrollMargin));
  }, []);

  useLayoutEffect(() => {
    updateScrollMargin();
  });

  useLayoutEffect(() => {
    window.addEventListener("resize", updateScrollMargin);
    return () => window.removeEventListener("resize", updateScrollMargin);
  }, [updateScrollMargin]);

  const virtualizer = useWindowVirtualizer({
    count: items.length,
    estimateSize: (index) => (items[index]?.type === "day" ? 40 : 82),
    getItemKey: getVirtualItemKey,
    overscan: 12,
    scrollMargin
  });

  function rememberPosition(event: MouseEvent<HTMLDivElement>) {
    if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    if (!(event.target instanceof Element) || !event.target.closest("[data-public-event-link]")) return;

    const scrollY = window.scrollY;
    const row = scrollY >= scrollMargin ? virtualizer.getVirtualItemForOffset(scrollY) : undefined;
    const position: FeedScrollPosition = {
      rowKey: row && items[row.index]?.key,
      offset: row ? scrollY - row.start : 0,
      scrollY
    };
    window.history.replaceState({ ...window.history.state, pinoFeedScroll: position }, "");
    restoredEntries.add(window.history.state);
    window.history.scrollRestoration = "manual";
  }

  useLayoutEffect(() => {
    if (!listRef.current) return;
    const listTop = listRef.current.getBoundingClientRect().top + window.scrollY;
    if (Math.abs(scrollMargin - listTop) > 0.5) return;
    let frame = 0;
    function restore(fromPageCache = false) {
      const entry = window.history.state;
      const position: FeedScrollPosition | undefined = entry?.pinoFeedScroll;
      if (!position || (!fromPageCache && restoredEntries.has(entry))) return;

      const index = items.findIndex((item) => item.key === position.rowKey);
      const rowOffset = index >= 0 ? virtualizer.getOffsetForIndex(index, "start")?.[0] : undefined;
      virtualizer.scrollToOffset(rowOffset === undefined ? position.scrollY : rowOffset + position.offset);
      if (rowOffset === undefined) {
        restoredEntries.add(entry);
        return;
      }

      // The first jump mounts the row. Correct the offset after it is measured.
      window.cancelAnimationFrame(frame);
      frame = window.requestAnimationFrame(() => {
        const row = listRef.current?.querySelector(`[data-index="${index}"]`);
        if (row && window.history.state === entry) {
          const rect = row.getBoundingClientRect();
          const offset = Math.min(position.offset, Math.max(0, rect.height - 1));
          virtualizer.scrollToOffset(window.scrollY + rect.top + offset);
        }
        restoredEntries.add(entry);
      });
    }

    function onPageShow(event: PageTransitionEvent) {
      if (event.persisted) restore(true);
    }

    restore();
    window.addEventListener("pageshow", onPageShow);
    return () => {
      window.removeEventListener("pageshow", onPageShow);
      window.cancelAnimationFrame(frame);
    };
  }, [items, scrollMargin, virtualizer]);

  return (
    <Box ref={listRef} pos="relative" w="100%" h={virtualizer.getTotalSize()} onClickCapture={rememberPosition}>
      {virtualizer.getVirtualItems().map((virtualRow) => {
        const item = items[virtualRow.index];
        if (!item) {
          return null;
        }
        return (
          <Box
            key={virtualRow.key}
            pos="absolute"
            top={0}
            left={0}
            w="100%"
            pb="xs"
            data-index={virtualRow.index}
            ref={virtualizer.measureElement}
            style={{
              transform: `translateY(${virtualRow.start - virtualizer.options.scrollMargin}px)`
            }}
          >
            {item.type === "day" ? (
              <Paper className={classes.dayHeader} withBorder p="xs" bg="wood.1" radius="sm">
                <Text component="h2" c="wood.9" size="sm" fw={700} m={0}>
                  {item.day.label}
                </Text>
                <HiddenDayControl occurrences={item.day.events} hiddenEventIds={hiddenEventIds} />
              </Paper>
            ) : (
              <EventLine
                occurrence={item.occurrence}
                timeZone={timeZone}
                isHidden={hiddenEventIds.has(item.occurrence.event.event_id)}
                onOpenPoster={setPosterEvent}
                onToggleHidden={() =>
                  hiddenEventIds.has(item.occurrence.event.event_id)
                    ? onShowEvent(item.occurrence.event.event_id)
                    : onHideEvent(item.occurrence.event.event_id)
                }
              />
            )}
          </Box>
        );
      })}
      <PosterPreview event={posterEvent} onClose={() => setPosterEvent(null)} />
    </Box>
  );
}

import { Box, Paper, Text } from "@mantine/core";
import classes from "./VirtualEventList.module.css";
import { defaultRangeExtractor, useWindowVirtualizer, type Range } from "@tanstack/react-virtual";
import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState, type MouseEvent } from "react";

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
  headerHeight,
  controlsHeight,
  timeZone,
  hiddenEventIds,
  onHideEvent,
  onShowEvent
}: {
  items: VirtualListItem[];
  headerHeight: number;
  controlsHeight: number;
  timeZone: string;
  hiddenEventIds: Set<string>;
  onHideEvent: (eventId: string) => void;
  onShowEvent: (eventId: string) => void;
}) {
  const listRef = useRef<HTMLDivElement>(null);
  const [posterEvent, setPosterEvent] = useState<EventItem | null>(null);
  const [scrollMargin, setScrollMargin] = useState(0);
  const getVirtualItemKey = useCallback((index: number) => items[index]?.key ?? index, [items]);
  const dayIndexes = useMemo(() => items.flatMap((item, index) => item.type === "day" ? [index] : []), [items]);
  const rangeExtractor = useCallback((range: Range) => {
    const indexes = defaultRangeExtractor(range);
    // Keep the current day's heading mounted even when its first event is far above the viewport.
    for (let i = dayIndexes.length - 1; i >= 0; i--) {
      const index = dayIndexes[i];
      if (index <= range.startIndex) {
        if (index < indexes[0]) indexes.unshift(index);
        break;
      }
    }
    return indexes;
  }, [dayIndexes]);
  const updateScrollMargin = useCallback(() => {
    const list = listRef.current;
    if (!list) return;
    const nextScrollMargin = list.getBoundingClientRect().top + window.scrollY;
    setScrollMargin((current) => (current === nextScrollMargin ? current : nextScrollMargin));
  }, []);

  useLayoutEffect(() => {
    updateScrollMargin();
  }, [updateScrollMargin, headerHeight, controlsHeight]);

  useEffect(() => {
    window.addEventListener("resize", updateScrollMargin);
    return () => window.removeEventListener("resize", updateScrollMargin);
  }, [updateScrollMargin]);

  const virtualizer = useWindowVirtualizer({
    count: items.length,
    estimateSize: (index) => (items[index]?.type === "day" ? 40 : 82),
    getItemKey: getVirtualItemKey,
    rangeExtractor,
    overscan: 12,
    scrollMargin
  });

  function rememberPosition(event: MouseEvent<HTMLDivElement>) {
    if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    if (!(event.target instanceof Element) || !event.target.closest("[data-event-detail-link]")) return;

    const scrollY = window.scrollY;
    const row = scrollY >= scrollMargin ? virtualizer.getVirtualItemForOffset(scrollY) : undefined;
    const position: FeedScrollPosition = {
      rowKey: row && items[row.index]?.key,
      offset: row ? scrollY - row.start : 0,
      scrollY
    };
    window.history.replaceState({ ...window.history.state, pinoFeedScroll: position }, "");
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
          const top = items[index].type === "day"
            ? row.parentElement?.getBoundingClientRect().top ?? rect.top
            : rect.top;
          virtualizer.scrollToOffset(window.scrollY + top + offset);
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

  const virtualRows = virtualizer.getVirtualItems();
  const totalSize = virtualizer.getTotalSize();
  return (
    <Box ref={listRef} pos="relative" w="100%" h={totalSize} onClickCapture={rememberPosition}>
      {virtualRows.map((virtualRow) => {
        const item = items[virtualRow.index];
        if (!item) {
          return null;
        }
        const top = virtualRow.start - scrollMargin;
        if (item.type === "day") {
          const nextDay = virtualRows.find((row) =>
            row.index > virtualRow.index && items[row.index]?.type === "day"
          );
          // Each heading sticks within the height of its own day, so the next heading pushes it off.
          const bottom = nextDay ? nextDay.start - scrollMargin : totalSize;
          return (
            <Box key={virtualRow.key} className={classes.daySection} style={{ top, height: bottom - top }}>
              <Box pos="sticky" top={headerHeight} pb="xs" data-index={virtualRow.index} ref={virtualizer.measureElement}>
                <Paper className={classes.dayHeader} withBorder p="xs" bg="wood.1" radius="sm">
                  <Text component="h2" c="wood.9" size="sm" fw={700} m={0}>
                    {item.day.label}
                  </Text>
                  <HiddenDayControl occurrences={item.day.events} hiddenEventIds={hiddenEventIds} />
                </Paper>
              </Box>
            </Box>
          );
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
              transform: `translateY(${top}px)`
            }}
          >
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
          </Box>
        );
      })}
      <PosterPreview event={posterEvent} onClose={() => setPosterEvent(null)} />
    </Box>
  );
}

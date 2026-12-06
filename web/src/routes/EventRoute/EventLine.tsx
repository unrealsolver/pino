import { ActionIcon, Anchor, Badge, Group, Image, Paper, Progress, Stack, Text, ThemeIcon, Tooltip, UnstyledButton } from "@mantine/core";
import classes from "./EventLine.module.css";
import { ExternalLink, Eye, EyeOff, MapPin } from "lucide-react";
import { Link, useLocation } from "react-router-dom";

import type { EventItem } from "../../api";
import {
  eventProgress,
  formatTimeRange,
  topCategories,
  type EventOccurrence
} from "../../eventUtils";

export function EventLine({
  occurrence,
  timeZone,
  isHidden,
  onOpenPoster,
  onToggleHidden
}: {
  occurrence: EventOccurrence;
  timeZone: string;
  isHidden: boolean;
  onOpenPoster: (event: EventItem) => void;
  onToggleHidden: () => void;
}) {
  const event = occurrence.event;
  const listLocation = useLocation();
  const posterSrc = event.images?.[0];
  const categories = topCategories(event);
  const progress = eventProgress(event, occurrence.day, timeZone);
  const cover = (
    <Image
      src={posterSrc}
      fallbackSrc="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='80' height='100'/%3E"
      alt=""
      loading="lazy"
      w={80}
      h={100}
      radius="sm"
      bg="wood.1"
    />
  );
  return (
    <Paper
      className={classes.eventLine}
      component="article"
      withBorder
      p="sm"
      bg={isHidden ? "wood.0" : "amber.0"}
      opacity={isHidden ? 0.56 : 1}
    >
      <div className={classes.eventTime}>
        <Text fw={600} c="amber.9">
          {formatTimeRange(event, occurrence.day, timeZone)}
        </Text>
        {progress && (
          <Tooltip
            label={`${progress.range} · relative to this calendar day`}
            withArrow
            events={{ hover: true, focus: true, touch: true }}
          >
            <div tabIndex={0} aria-label={`${progress.label}, ${progress.range}`}>
              <Text size="xs" c="wood.7" my="xs">{progress.label}</Text>
              <Progress
                value={progress.value}
                size="xs"
                radius="xl"
                color="amber"
                aria-label="Event duration elapsed"
              />
            </div>
          </Tooltip>
        )}
      </div>
      <div className={classes.eventMain}>
        {posterSrc ? (
          <UnstyledButton
            aria-label={`View poster for ${event.title}`}
            aria-haspopup="dialog"
            onClick={() => onOpenPoster(event)}
          >
            {cover}
          </UnstyledButton>
        ) : cover}
        <Stack gap={0} miw={0} mih={100}>
          <Group gap="xs" wrap="nowrap" align="start">
            <Text role="heading" aria-level={3} className={classes.breakAnywhere} miw={0} fw={600} lineClamp={2}>
              <Anchor
                component={Link}
                to={event.event_path ?? `/event/${encodeURIComponent(event.event_id)}`}
                state={{
                  listPath: listLocation.pathname + listLocation.search + listLocation.hash,
                  startsAt: event.starts_at,
                  endsAt: event.ends_at,
                  timeZone
                }}
                c="inherit"
                fw="inherit"
              >
                {event.title}
              </Anchor>
            </Text>
            {event.url && (
              <ActionIcon
                component="a"
                href={event.url}
                target="_blank"
                rel="noreferrer"
                aria-label={`Open ${event.title}`}
                size="sm"
                variant="subtle"
              >
                <ExternalLink size={14} />
              </ActionIcon>
            )}
            <Text textWrap="nowrap" size="xs" c="wood.7">{event.source}</Text>
          </Group>
          {event.text && (
            <Text size="sm" c="dimmed" lineClamp={2}>
              {event.text}
            </Text>
          )}
          {event.location && (
            <Group gap="0">
              <ThemeIcon variant="subtle" size="sm" ml="-xs">
                <MapPin size={14} />
              </ThemeIcon>
              <Text size="sm" c="dimmed">{event.location}</Text>
            </Group>
          )}
          <Text className={classes.breakAnywhere} mt="auto" pt="xs" size="xs" c="wood.6">
            {event.short_title && <>Short title · {event.short_title}{" · "}</>}
            Public event ID{" · "}
            <Text component="span" inherit c="wood.7" className={classes.selectableId}>
              {event.event_id}
            </Text>
          </Text>
        </Stack>
      </div>
      <Group className={classes.eventTags} gap="xs" wrap="wrap">
        {categories.map((category) => (
          <Badge key={category} size="sm" variant="light" color="wood">
            {category}
          </Badge>
        ))}
      </Group>
      <Tooltip label={isHidden ? "Show event" : "Hide event"} withArrow>
        <ActionIcon
          className={classes.eventHide}
          size="sm"
          variant="subtle"
          color="wood"
          aria-label={isHidden ? "Show event" : "Hide event"}
          onClick={onToggleHidden}
        >
          {isHidden ? <Eye size={15} /> : <EyeOff size={15} />}
        </ActionIcon>
      </Tooltip>
    </Paper>
  );
}

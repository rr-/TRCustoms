import { useQuery } from "@tanstack/react-query";
import { useEffect } from "react";
import { useNavigate, useParams } from "react-router-dom";
import {
  InfoMessage,
  InfoMessageType,
} from "src/components/common/InfoMessage";
import { Loader } from "src/components/common/Loader";
import { MessageReplyForm } from "src/components/forms/MessageReplyForm";
import { PlainLayout } from "src/components/layouts/PlainLayout";
import { UserLink } from "src/components/links/UserLink";
import { ResponseErrorPage } from "src/components/pages/ErrorPage";
import { MessageService } from "src/services/MessageService";
import { queryKeys } from "src/services/queryKeys";
import { usePageMetadata } from "src/stores/pageMetadata";
import { useUser } from "src/stores/user";

const ThreadReplyPage = () => {
  const { threadId = "" } = useParams();
  const navigate = useNavigate();
  const { fetchUser } = useUser();
  const result = useQuery({
    queryKey: queryKeys.messages.thread(threadId),
    queryFn: () => MessageService.getThread(+threadId),
  });

  useEffect(() => {
    if (result.dataUpdatedAt) fetchUser();
  }, [result.dataUpdatedAt, fetchUser]);

  usePageMetadata(
    () => ({
      ready: !result.isLoading,
      title: result.data?.other_user
        ? `Reply to ${result.data.other_user.username}`
        : "Reply to conversation",
    }),
    [result],
  );

  if (result.error) return <ResponseErrorPage error={result.error} />;
  if (!result.data) return <Loader />;

  const thread = result.data;
  const goBack = () => navigate(`/messages/threads/${thread.id}`);
  return (
    <PlainLayout
      header={
        <>
          Reply to:{" "}
          {thread.other_user ? (
            <UserLink user={thread.other_user} />
          ) : (
            "a deleted user"
          )}
          {thread.replies_as_administrator && " (as Administration)"}
        </>
      }
    >
      {thread.can_reply ? (
        <MessageReplyForm thread={thread} onCancel={goBack} onSubmit={goBack} />
      ) : (
        <InfoMessage type={InfoMessageType.Info}>
          You can no longer reply to this conversation.
        </InfoMessage>
      )}
    </PlainLayout>
  );
};

export { ThreadReplyPage };

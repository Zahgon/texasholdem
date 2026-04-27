"""The history module includes various dataclasses intended
to keep the history of the game to be able to replay hands and
export/import notation of the game.

Texas Hold Em Notation Conventions:

    - The button is assigned ID 0
    - Each action is a tuple :code:`(player_id, action_type, total)`
    - The winner section is a per-pot tuple :code:`(Pot id, amount, best rank, winner ids)`

"""
from __future__ import annotations
from typing import Optional, Union, Tuple, List, Dict
from dataclasses import dataclass
from pathlib import Path
import os

from texasholdem.game.action_type import ActionType
from texasholdem.card.card import Card
from texasholdem.game.hand_phase import HandPhase
from texasholdem.evaluator import evaluator


FILE_EXTENSION = "pgn"
"""
The extension for the game notation file.

"""


class HistoryImportError(Exception):
    """
    The history classes will throw this error if it cannot import the given PGN file.

    """


@dataclass()
class PrehandHistory:
    """
    History of the Prehand Phase

    """

    btn_loc: int
    """
    The id of the player with the button
    """
    big_blind: int
    """
    The id of the player with the big blind
    """
    small_blind: int
    """
    The id of the player with the small blind
    """
    player_chips: Dict[int, int]
    """
    The number of chips for each player
    """
    player_cards: Dict[int, List[Card]]
    """
    The cards for each player
    """

    def to_string(self, canon_ids: Dict[int, int]) -> str:
        """
        Arguments:
            canon_ids (Dict[int, int]): Map of old_id -> new_id where the new btn_loc is 0
        Returns:
            str: The string representation of the prehand history: blind sizes, chips, and cards

        """
        pass

    @staticmethod
    def from_string(string: str) -> PrehandHistory:
        """
        Reverse of to_string()

        Arguments:
            string (str): The string as returned from to_string()
        Returns:
            PrehandHistory: The prehand history as represented by the string
        Raises:
            HistoryImportError: If missing information or a mismatch between cards and chips

        """
        pass


@dataclass()
class PlayerAction:
    """
    History of a Player Action

    """

    player_id: int
    """
    The player id
    """
    action_type: ActionType
    """
    The action type
    """
    total: Optional[int] = None
    """
    The total raise amount
    """
    value: Optional[int] = None
    """
    The amount raised
    """

    def to_string(self, canon_ids: Dict[int, int]) -> str:
        """
        Arguments:
            canon_ids (Dict[int, int]): Map of old_id -> new_id where the new btn_loc is 0
        Returns:
            str: The string representation of a player action: id, action, amount
        """
        pass

    @staticmethod
    def from_string(string: str) -> PlayerAction:
        """
        Reverse of to_string()

        Arguments:
            string (str): The string as returned from to_string()
        Returns:
            PlayerAction: The player action as represented by the string
        """
        pass

    def __str__(self) -> str:
        return (
            f"Player {self.player_id} {self.action_type.name}"
            f"{f' to {self.total}' if self.action_type == ActionType.RAISE else ''}"
        )


@dataclass()
class BettingRoundHistory:
    """
    History of a Betting Round

    """

    new_cards: List[Card]
    """
    The new cards that were added this round
    """
    actions: List[PlayerAction]
    """
    A list of PlayerActions
    """

    def to_string(self, canon_ids: Dict[int, int]) -> str:
        """
        Arguments:
            canon_ids (Dict[int, int]): Map of old_id -> new_id where the new btn_loc is 0
        Returns:
            str: The string representation of the betting round history:
                new cards revealed, ordered list of actions
        """
        pass

    @staticmethod
    def from_string(string: str) -> BettingRoundHistory:
        """
        Reverse of to_string()

        Arguments:
            string (str): The string as returned from to_string()
        Returns:
            BettingRoundHistory: The betting round as represented by the string
        """
        pass


@dataclass()
class SettleHistory:
    """
    History of the Settle Phase

    """

    new_cards: List[Card]
    """
    The new cards that were added this round
    """
    pot_winners: Dict[int, Tuple[int, int, List[int]]]
    """
    A map from pot_id to a tuple of winner data :code:`amount, best rank, list of winners`
    """

    def to_string(self, canon_ids: Dict[int, int]) -> str:
        """
        Arguments:
            canon_ids (Dict[int, int]): Map of old_id -> new_id where the new btn_loc is 0
        Returns:
            str: The string representation of the settle history: new cards revealed,
                and the winners per pot: (pot_id, total_amount, best_rank, winners list)
        """
        pass

    @staticmethod
    def from_string(string: str) -> SettleHistory:
        """
        Reverse of to_string()

        Arguments:
            string (str): The string as returned from to_string()
        Returns:
            SettleHistory: The settle history as represented by the string
        """
        pass

    def __str__(self) -> str:
        pot_lists = []
        for pot_id, (amount, best_rank, winners_list) in self.pot_winners.items():
            winners_list = [str(winner) for winner in winners_list]
            single = len(winners_list) > 0
            rank_str = (
                f" with a {evaluator.rank_to_string(best_rank)}"
                if best_rank != -1
                else ""
            )

            pot_lists.append(
                f"Player{'s' if not single else ''} "
                f"{', '.join(winners_list)} {'wins' if single else 'splits'} "
                f"Pot {pot_id} (Chips {amount}){rank_str}"
            )
        return "\n".join(pot_lists)


@dataclass()
class History:
    """
    History class of a hand of TexasHoldEm. Includes one history item for each HandPhase.
    In total, this constitutes a minimal amount of information necessary to replay a hand.

    This class also includes :meth:`to_string()` and :meth:`from_string()` methods which
    provides ways to write / read human-readable information to / from files.

    """

    prehand: PrehandHistory = None
    """
    The Prehand History
    """
    preflop: BettingRoundHistory = None
    """
    The Preflop History
    """
    settle: SettleHistory = None
    """
    The Settle History
    """
    flop: Optional[BettingRoundHistory] = None
    """
    The Flop History
    """
    turn: Optional[BettingRoundHistory] = None
    """
    The Turn History
    """
    river: Optional[BettingRoundHistory] = None
    """
    The River History
    """

    def to_string(self) -> str:
        """
        Returns the string representation of the hand history, including the blind sizes,
        chips, players cards, in addition to revealed cards per street and an ordered list
        of actions per street. By convention, we assign the button an ID of 0 in this
        representation.

        Returns:
            str: The string representation of the hand history.

        """
        pass

    @staticmethod
    def _strip_comments(string: str) -> str:
        """
        Arguments:
            string (str): A history string
        Returns:
            str: The history string without comments.

        """
        pass

    @staticmethod
    def from_string(string: str) -> History:
        """
        Reverse of :meth:`to_string()`

        Arguments:
            string (str): The string as returned from :meth:`to_string()`
        Returns:
            History: The hand history as represented by the string
        Raises:
            HistoryImportError: If the PGN file is invalid

        """
        pass

    def export_history(
        self, path: Union[str, os.PathLike] = "./texas.pgn"
    ) -> os.PathLike:
        """
        Exports the hand history to a human-readable file. If a directory is given,
        finds a name of the form :code:`texas(n).pgn` to export to. PGN files can consequently
        be imported with :meth:`import_history()`.

        Arguments:
            path (str | os.PathLike]): The directory or file to export the history to, defaults
                to the current working directory at the file `./texas.pgn`
        Returns:
            os.PathLike: The path to the history file

        """
        pass

    @staticmethod
    def import_history(path: Union[str, os.PathLike]) -> History:
        """
        Import a PGN file i.e. as exported from :meth:`export_history()`. Returns an
        iterator over game states as specified from the history.

        Arguments:
            path (str | os.PathLike): The PGN file to import from
        Returns:
            History: The history object represented by the PGN file
        Raises:
            HistoryImportError: If the file given does not exist or if the file is invalid

        """
        pass

    def _check_missing_sections(self):
        """
        Raises:
            HistoryImportError: If there is a section missing

        """
        pass

    def _check_unique_cards(self):
        """
        Raises:
            HistoryImportError: If the cards in the history are not unique

        """
        pass

    def _check_correct_board_len(self):
        """
        Raises:
            HistoryImportError: If the cards do not come out in the proper amount

        """
        pass

    def __setitem__(
        self,
        hand_phase: HandPhase,
        history: Union[PrehandHistory, BettingRoundHistory, SettleHistory],
    ) -> None:
        setattr(self, hand_phase.name.lower(), history)

    def __getitem__(
        self, hand_phase: HandPhase
    ) -> Union[PrehandHistory, BettingRoundHistory, SettleHistory]:
        return getattr(self, hand_phase.name.lower())

    def __contains__(self, hand_phase: HandPhase) -> bool:
        if self.__getitem__(hand_phase):
            return True
        return False

    def combined_actions(self) -> list[PlayerAction]:
        """
        A list of :class:`PlayerAction` objects that was taken.

        Returns:
            list[PlayerAction]: The cumulative actions of all players in the game
        """
        pass
